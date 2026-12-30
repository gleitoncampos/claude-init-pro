# Contrato de inventário e plano v1

`detect.py` produz o inventário. `plan.py --dry-run` produz um plano que contém esse inventário. O contrato Python e os validadores ficam em `skills/init/scripts/contract.py`. A versão 1 é somente leitura e mantém o formato JSON da preview.

## Inventário

| Campo | Conteúdo |
|---|---|
| `schema_version` | Inteiro `1` |
| `facts` | Registros com `kind`, `value`, `evidence` e `confidence`. Tipos aceitos são `stack`, `package_manager_signal`, `project_signal` e `formatter_signal`. A preview emite confiança `declared`. |
| `commands` | Registros com `command`, `evidence` e `execution_review_required`, sempre `true`. |
| `existing_configuration`, `sensitive_path_presence` | Listas de caminhos relativos ao alvo. Presença de caminho sensível não inclui conteúdo. |
| `conflicts`, `limitations` | Listas de mensagens para revisão. |

Exemplo de fato e de comando:

```json
{"kind":"stack","value":"Node.js","evidence":"package.json","confidence":"declared"}
{"command":"pnpm run test","evidence":"package.json:scripts.test","execution_review_required":true}
```

A fonte é um caminho relativo, opcionalmente seguido de `:` e uma chave declarada, como `scripts.test`. A validação é estrutural. O detector é responsável por verificar a presença da evidência. A validação não executa comandos nem abre caminhos. Campos, tipos, versões e formatos desconhecidos são rejeitados. A descoberta omite sinais sem evidência ou informa conflitos e limitações quando aplicável.

## Plano

O plano inclui `schema_version`, `mode` igual a `dry-run`, `apply_available` igual a `false`, `inventory`, `actions` e `plan_sha256`, além do campo opcional `hooks_requested`. Cada ação tem `action` e `path`. A ação `propose_create` exige `diff`. Novas propostas de criação registram `preconditions.exists: false` e `result_sha256`, o SHA-256 dos bytes UTF-8 propostos. A validação confere a consistência do hash com o diff. Planos anteriores da preview v1 continuam legíveis. Essas precondições registram expectativas do plano e não autorizam escrita. As ações `review`, `skip` e `deferred` exigem `reason`.

```json
{"action":"review","path":"CLAUDE.md","reason":"Existing instructions, ignore configuration or conflicts require manual review; no overwrite proposed."}
```

O SHA-256 usa os bytes UTF-8 do plano sem `plan_sha256`. O JSON canônico ordena chaves, preserva a ordem das listas, elimina espaços de formatação e mantém Unicode sem escapes desnecessários. A saída da CLI é formatada para leitura. Cópias do projeto com as mesmas evidências e ações produzem o mesmo hash mesmo em diretórios absolutos diferentes.

`hooks_requested` lista os hooks opt-in escolhidos, em ordem alfabética, sem repetição e dentro de `format` e `guard`. Ausente equivale a `[]`. O campo só entra no plano quando há escolha, então planos sem hooks mantêm o mesmo hash. Escolha com `python3 skills/init/scripts/plan.py --root <alvo> --hooks guard,format`. Com `guard`, o apply grava `.claude/hooks/guard.py` e o registro em `.claude/settings.json`. Com `format`, grava `.claude/hooks/format.py` e o registro `PostToolUse` só quando o inventário declara exatamente um formatter suportado (`prettier`, `@biomejs/biome` ou `ruff`); sem nenhum, a ação fica `deferred` e o settings não ganha `PostToolUse`.

## Propostas para arquivos existentes

`propose_modify` inclui `path`, `strategy`, `preview`, `preconditions.exists: true`, `preconditions.original_sha256` e `result_sha256`. A prévia mostra apenas o texto novo produzido pelo plugin. Um diff unificado de arquivos existentes poderia revelar valores antigos ou linhas de contexto privadas. A prévia de modificação serve para revisão e não é um patch. O apply recomputa o resultado a partir do arquivo atual e verifica os dois hashes.

- `managed_discovery` substitui uma única seção delimitada pelos marcadores de descoberta. Preserva os bytes fora da seção e exige revisão quando os marcadores são ausentes ou ambíguos.
- `add_policy_rules` acrescenta regras fixas às listas de permissões `ask` e `deny`. Preserva chaves, valores e regras existentes. Quando há mudanças, o resultado é serializado como JSON indentado. Settings existente com `defaultMode: bypassPermissions`, `allow` Bash cujo curinga pode valer por uma linha de comando inteira ou `allow` Bash cujo padrão cobre uma regra que a proposta poria em `ask` ou `deny` (por exemplo, `Bash(git push*)`) vira `review` com o motivo, sem proposta. O curinga vale por um comando inteiro quando: a regra é `Bash`, `Bash(*)`, `Bash(**)` ou `Bash(:*)`; antes do primeiro `*` só há atribuições (`Bash(FOO=1 *)`); o programa, pelo nome base, executa os argumentos como comando — `bash`, `sh`, `zsh`, `dash`, `ksh`, `fish`, `pwsh`, `powershell`, `busybox`, `env`, `sudo`, `doas`, `su`, `xargs`, `eval`, `exec`, `command`, `builtin`, `nohup`, `nice`, `ionice`, `stdbuf`, `timeout`, `time`, `chroot`, `setsid`, `flock`, `watch` ou `find` — com qualquer coisa antes do `*` (`Bash(/bin/bash *)`, `Bash(timeout 5 *)`, `Bash(sudo -u root *)`); o programa tem, em qualquer posição antes do `*`, um subcomando que executa outro comando ou pacote baixado — `npm exec`/`x`, `pnpm exec`/`dlx`, `yarn exec`/`dlx`, `bun x`, `uv run`/`tool`, `poetry run`, `pipx run`, `pdm run`, `hatch run`, `docker` e `podman` `run`/`exec` ou `kubectl exec` (`Bash(uv --quiet run *)`, `Bash(kubectl -n prod exec *)`, `Bash(docker compose run *)`); o `*` está colado ao nome do programa (`Bash(py*)`); ou um interpretador ou ferramenta que roda código ou alcança o `deny` só com opções — `python` (com ou sem sufixo de versão, como `python3.12`), `pypy`, `node`, `nodejs`, `deno`, `bun`, `php`, `perl`, `ruby`, `lua`, `luajit`, `Rscript`, `osascript`, `npx`, `pnpx`, `bunx`, `uvx`, `git` ou `rm` — tem só opções antes do `*` (`Bash(npx *)`, `Bash(python3.12 *)`, `Bash(git -c *)`, `Bash(rm -Rf *)`). Outros programas com só opções antes do `*`, como `Bash(ls:*)`, `Bash(cat *)`, `Bash(pytest *)`, `Bash(prettier --write *)` e `Bash(./script.sh *)`, seguem para `propose_modify`. A sintaxe `:*` é lida como ` *`, e opções globais do Git antes do subcomando (`-C.`, `-C <dir>`, `-c <valor>`, `--git-dir <dir>`, `--<opção>=<valor>` e afins) são descartadas antes de comparar, então `Bash(git -C . push *)` e `Bash(git --git-dir .git push *)` cobrem o `ask` `Bash(git push *)`. Regra sem `*` só conta quando é igual a uma regra proposta: `Bash(sh -c)` e `Bash(bash --version)` seguem para `propose_modify`. Fora da checagem: programa fora dessas listas cujo argumento executa comando (`sed` com `e`, `awk` com `system`, `tar --to-command`, `make`, alias do Git) quando há subcomando ou operando fixo antes do `*` (`Bash(git log *)`, `Bash(npm run build *)`) ou quando o programa não está nas listas e só há opções antes do `*`, opção de wrapper desconhecida e regras de `ask`/`deny` existentes que contradigam a proposta.
- `append_local_ignores` acrescenta regras de arquivos locais ou backup que faltam em um `.gitignore` existente. O planner verifica a eficácia das novas regras antes de propor o merge. Uma exceção aninhada ou artefato local já rastreado exige revisão. O planner não recria o arquivo se não houver um.

O planner consulta regras de ignore de cada destino em uma área temporária. Ignorados ou resultados indisponíveis exigem revisão. Formatos Git fora do suporte do relatório ficam fora do merge automático. A inspeção e a proposta são somente leitura no alvo e não estabelecem que a árvore Git está limpa.

## Aprovação

O hash identifica o conteúdo do plano. O protocolo de apply da [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) exige aprovação explícita vinculada à revisão do plano, à identidade do alvo, às precondições e à escolha de hooks. O apply revalida esses vínculos antes da primeira escrita. Dois alvos de conteúdo idêntico podem compartilhar o hash e exigem aprovações próprias. A preview não gera nem consome aprovações.

## Relatório de metadados do filesystem e Git

`scan_filesystem` em `skills/init/scripts/filesystem.py` é a base da #5. A função percorre diretórios por descritor e devolve caminhos relativos de arquivos e avisos de exclusão ou leitura incompleta. Os limites padrão são 10.000 entradas, 12 níveis de subdiretório abaixo da raiz e 512 KiB por arquivo candidato. Se as entradas de um diretório excederem o orçamento restante, a função omite o diretório inteiro e registra o limite. Isso evita uma seleção que dependa da ordem de leitura do disco. A detecção de excesso usa uma entrada adicional por diretório inspecionado.

A varredura lê somente metadados. Ela pula diretórios vendorizados conhecidos e sinaliza caminhos sensíveis conhecidos sem abrir arquivos. Durante a varredura, a função registra links simbólicos encontrados, incluindo links quebrados, sem segui-los. Na seleção da raiz informada pelo chamador, a função recusa um link no componente final. Componentes anteriores do caminho selecionado são resolvidos pelo sistema operacional. Descritores de diretório reduzem corridas entre a inspeção da entrada e a abertura. A leitura representa uma árvore em movimento. O resultado pode ficar incompleto se o alvo mudar durante a varredura.

Use `python3 skills/init/scripts/detect.py --filesystem --root <alvo>` para emitir o relatório JSON v1 com `files`, `notices`, `incomplete` e `git`. O relatório é separado do inventário de sinais da preview e fica fora do hash do plano. `incomplete` indica limites, falhas de leitura ou metadados Git indisponíveis.

A classificação usa uma área temporária e o Git instalado. Copia apenas índices ordinários, `.git/info/exclude` e arquivos `.gitignore` regulares e limitados. Aplica as regras de ignore por diretório antes da descida e mantém visíveis caminhos rastreados. Não carrega configuração, objetos, hooks ou filtros do alvo. Exclusões globais, worktrees com metadados externos e índices compartilhados ficam fora dessa leitura. A área temporária é removida após a consulta.

O estado Git é `not_repository`, `unsupported`, `changes_detected` ou `unknown`. `changes_detected` sinaliza candidato não rastreado ou metadados diferentes dos do índice. A comparação não abre arquivos do projeto e não equivale a `git status`. Mudanças só no estágio, remoções e mudanças com metadados coincidentes podem ficar em `unknown`. `tracked_sensitive` lista apenas caminhos reconhecidos no índice, sem valores.

## Pré-checagem do apply

A pré-checagem da #11 pode ser executada contra um plano salvo. Ela replaneja o alvo, recusa alterações desde a revisão e verifica a identidade do diretório. O identificador de aprovação vincula o caminho absoluto, dispositivo, inode, hash do plano, precondições e a lista de hooks escolhidos. A pré-checagem replaneja com o `hooks_requested` do plano salvo; trocar a escolha exige nova aprovação. Duas cópias com o mesmo hash de plano têm identificadores de aprovação distintos. O formato é `<nonce>.<digest>`: `nonce` tem 32 hex sorteados por `secrets.token_hex(16)` a cada pré-checagem, e `digest` é o SHA-256 do JSON canônico do vínculo acrescido de `nonce`. Cada pré-checagem sem `--approval` gera um identificador novo. Com `--approval`, o nonce é lido do token e o digest é recalculado sobre o vínculo atual e comparado com `hmac.compare_digest`; um token malformado ou adulterado recebe o mesmo erro de aprovação.

```sh
python3 skills/init/scripts/apply_preflight.py --root /caminho/do/projeto --plan-file /tmp/init-plan.json
python3 skills/init/scripts/apply_preflight.py --root /caminho/do/projeto --plan-file /tmp/init-plan.json --approval ID_REVISADO
```

A primeira execução apresenta o identificador e as alterações esperadas. A segunda confere o identificador informado. Ele é uma confirmação de revisão explícita e não autentica um terceiro. O resultado tem `write_available: true`: a aprovação pode ser consumida por `apply.py`. O payload do plano continua com `mode: "dry-run"` e `apply_available: false`, porque o plano não escreve. O apply verifica a aprovação e as precondições novamente junto à escrita, pela mesma raiz aberta. A pré-checagem não cria backups, não ativa hooks e não grava arquivos do alvo.

## Apply experimental para novos arquivos

O apply da #11 roda pela CLI Python. O `/init-pro:init` executa plano, preflight, aprovação explícita do `approval_id`, apply e, após interrupção, `--recover`; o estado padrão do comando é `${XDG_STATE_HOME:-$HOME/.local/state}/init-pro/<16 primeiros hex do SHA-256 do realpath do alvo>`, criado com `0700`. Ele aceita criações de `CLAUDE.md`, `.claude/rules/tests.md` e `.claude/settings.json` e modificações (`propose_modify`) de `CLAUDE.md`, `.claude/settings.json` e `.gitignore`. Planos com revisão manual são recusados. Use um diretório privado (`0700`) fora do projeto e no mesmo filesystem, em uma fixture descartável.

```sh
mkdir -m 700 /caminho/privado/init-state
python3 skills/init/scripts/plan.py --root /caminho/do/projeto > /tmp/init-plan.json
python3 skills/init/scripts/apply_preflight.py --root /caminho/do/projeto --plan-file /tmp/init-plan.json
python3 skills/init/scripts/apply.py --root /caminho/do/projeto --state-dir /caminho/privado/init-state --plan-file /tmp/init-plan.json --approval ID_REVISADO
```

Cada aprovação é de uso único. Antes da primeira escrita no alvo, o apply registra `<estado>/approvals/<SHA-256 do token>` com criação exclusiva (`O_EXCL`) e `fsync` do arquivo e do diretório. Um token já registrado é recusado com `Approval was already used; run the preflight again and approve the new approval_id`, antes de replanejar e sem escrever nada. O registro permanece mesmo se o apply falhar e fizer rollback; para reaplicar, rode a pré-checagem de novo e aprove o novo identificador.

O apply replaneja antes de escrever. Ele sincroniza conteúdo e journal no estado privado antes da primeira publicação. Cada arquivo aparece pronto no destino por um link atômico que falha se o nome já existir. Numa modificação, o original é retirado do destino por `rename` para o estado privado (`<estado>/pending/backup-N`), conferido por inode e hash, e só então o resultado é publicado por link. O destino nunca é sobrescrito: se um editor salvar o arquivo antes da retirada, ele é devolvido e o apply aborta; se recriar o arquivo depois dela, o arquivo do editor fica no lugar e o original vai para `<estado>/backups/<uuid>/`. Os arquivos gerados têm modo `0600`. O fluxo não executa comandos do alvo, não altera o índice do Git e não ativa hooks.

Se houver interrupção, execute `apply.py --recover --root <alvo> --state-dir <estado>`. A recuperação remove apenas arquivos da transação e devolve os originais das modificações ao destino. Como na publicação, o rollback (em processo ou por `--recover`) retira o arquivo do destino por `rename` para `<estado>/pending/rollback-N` e só o apaga se o que foi retirado tiver o inode e o hash esperados; um arquivo salvo por um editor nesse intervalo volta ao destino por link, sem sobrescrever. Se o destino já estiver ocupado de novo, esse arquivo fica em `<estado>/pending/rollback-N`, citado no conflito do apply e de cada `--recover`, que tenta devolvê-lo outra vez. O resultado lista `removed`, `restored` e `conflicts`. Se encontrar conteúdo modificado, preserva o arquivo e lista o conflito; o arquivo retirado do destino numa modificação em conflito (o original ou uma versão salva antes da retirada) fica em `<estado>/backups/<uuid>/`, citado no conflito. O journal registra o inode desse arquivo antes de movê-lo, e esse caminho aparece no erro do apply e em cada `--recover` seguinte, que mantém o journal enquanto o arquivo retido estiver em `backups/`; depois de tratá-lo, mova-o para fora de `backups/` e rode `--recover` de novo. Diretórios vazios criados durante o apply podem permanecer. O próximo plano aceita um diretório de rules verificado como vazio. Um encerramento durante a limpeza pode deixar uma pasta `finished-*` no estado privado, com os originais ainda em `backup-N`. Isso não reverte uma transação já concluída.

Use o mesmo estado para todas as operações de uma fixture. O bloqueio cobre operações concorrentes com esse estado. Interrompa editores externos durante o apply e a recuperação. Esses processos não participam do bloqueio; o apply e o rollback nunca apagam um arquivo deles, mas a disputa pode terminar em conflito. A publicação é atômica por arquivo. A transação completa é recuperável pelo journal, sem atomicidade de grupo.

Depois de publicar todas as entradas e antes de encerrar a transação, o apply relê cada arquivo escrito pela raiz aberta, sem seguir links simbólicos. `.claude/settings.json` precisa ser um objeto JSON sem chaves duplicadas; `.claude/rules/*.md` precisa abrir com `---`, ter a linha `paths:` seguida de ao menos um item `  - "<glob>"` e fechar o cabeçalho com `---`; `CLAUDE.md` tem no máximo 200 linhas. Uma falha levanta `Post-apply validation failed: <caminho>` depois do mesmo rollback de uma falha de publicação, inclusive o relato de conflitos.

No sucesso, o apply devolve `{"created": [...], "modified": [...], "backup": "<uuid>" | null, "validated": [...], "checklist": [...], "warnings": [...]}`. `validated` lista os caminhos conferidos (criados e modificados). `checklist` é fixo: `/context`, `/permissions`, `/hooks`, `/mcp` e `claude doctor`, para conferir no Claude Code. `warnings` repete limitações do inventário que pedem ação antes de aprovar; hoje, com `.git` presente na raiz, a frase "Git working tree state is not checked; review git status for the listed paths before approving.", que o detector também põe em `limitations` sem executar `git`. Os originais das modificações vão para `<estado>/backups/<uuid>/` depois que a transação é encerrada, com `/` do caminho trocado por `__` (por exemplo, `.claude__settings.json`) e modo `0600`. Se o modo não puder ser ajustado (por exemplo, original de outro dono), o backup mantém o modo original e `warnings` avisa. Depois do encerramento, nenhuma falha vira erro: se mover os originais ou limpar a transação falhar, o apply devolve o resultado com um aviso em `warnings` que cita `finished-*/` e `backups/<uuid>/` no estado privado. O backup fica no estado privado, não em `.claude/.init-backup/` dentro do projeto, e é retido até remoção manual.
