# Modelo de ameaças

O alvo é dado não confiável, incluindo manifests, documentação, scripts, configurações, links simbólicos e conteúdo de saída. Nunca executar código para descobrir contexto; não importar módulos do alvo nem rodar make, testes ou formatadores durante detecção.

## Antes de habilitar escrita

1. Inventário limitado com semântica gitignore e controle de symlinks, traversal e corridas de filesystem.
2. Plano canônico com hashes do conteúdo original e resultado, aprovação vinculada ao plano, revalidação de precondições, rejeição de caminho fora da raiz e conflitos. Nunca confiar em paths vindos do plano sem validar.
3. Merge conservador de settings e seções marcadas, com deduplicação. Não imprimir conteúdo potencialmente secreto em diffs ou backups exportáveis. JSON/YAML estritos.
4. Backups privados, gitignored antes de criar, escrita atômica por arquivo, rollback verificável e tratamento de falha parcial e árvore suja. Nunca adicionar ou commitar o alvo.
5. Não autorizar scripts do alvo só por constarem no manifesto. Revisão explícita de comandos executáveis, inclusive formatter. Hooks sem instalação automática, sem rede, com timeout e testes.
6. Permissões/hook guard complementam, mas não substituem sandbox. Não prometer isolamento de shell por regex; teste adversarial de aliases, caminhos, wrappers e composição.
7. Nunca transmitir valores de segredos. Não coletar telemetria por padrão. Não registrar hooks globais no plugin.

A preview não é uma fronteira de segurança. Os testes atuais demonstram comportamento limitado em fixtures estáticas, não proteção contra atacantes concorrentes ou cobertura exaustiva de segredos.

## Guard PreToolUse opt-in

Com `--hooks guard` e aprovação, o apply grava `.claude/hooks/guard.py` (modo `0700`) e o registra em `.claude/settings.json` com timeout de 5 s. O script só usa a stdlib, não acessa a rede e não escreve nada. Bloqueia com exit 2 a edição de `.env`, `.env.*` (exceto `.env.example`) e de caminhos com componente `.git`, além de `rm` recursivo e forçado em `/`, `~`, `.`, `..`, e em caminhos feitos só deles e de glob sem nome literal (`~/../..`, `/tmp/..`, `~/build/..`, `*`, `.*`, `?*`, `.??*`, `[!.]*`, `../*`, `~/[a-z]*`, `/*/*`, `./*/*`), também escritos como `$HOME`, `${HOME}`, `~+`, `$PWD`, `**` ou `.//*` ou dentro de chaves com vírgula (`{~,x}`, `{*,.*}`, `{.,x}/*`; mais de 64 alternativas bloqueia), `git push --force`, `git reset --hard` e `git clean -f -d`. Entrada inválida ou comando que o `shlex` não consegue ler também bloqueia.

Antes de achar o nome do comando, o guard descarta atribuições, redirecionamentos (`>/dev/null`, `2>&1`, `>|`), palavras reservadas que podem anteceder um comando (`if`, `then`, `elif`, `else`, `while`, `until`, `do`, `{`, `}`, `!`, `coproc` e `function` com o nome) e os wrappers `sudo`, `doas`, `env` (com `-S` lido como comando), `command`, `exec`, `nice`, `nohup`, `time`, `timeout`, `xargs`, `stdbuf`, `ionice` e `busybox`. Desce em `-c` de `bash`, `sh`, `zsh`, `dash`, `ksh` e `fish` e, no `fish`, em todo `-c`, `-C`, `--command` e `--init-command`, até três níveis. Aceita abreviação de opção longa do Git (`--har`, `--forc`) e do `rm` (`--rec`, `--forc`) e compara caminhos sem diferenciar maiúsculas, porque sistemas de arquivos como o padrão do macOS abrem `.ENV` como `.env`.

O guard complementa o `permissions.deny` e não é fronteira de segurança. Bypasses conhecidos:

- `eval` e substituições que montam o comando em tempo de execução;
- comando guardado em variável (`CMD="rm -rf /"; $CMD`);
- script em arquivo executado depois (`bash script.sh`);
- alias ou função definidos na sessão;
- interpretadores com código inline, como `python -c`;
- substituição de comando entre crases ou dentro de aspas duplas (`` echo `rm -rf /` ``, `echo "$(rm -rf /)"`) e process substitution (`diff <(rm -rf /) x`), cujo conteúdo não é inspecionado;
- wrappers fora da lista acima, como `su -c`, `script -c`, `flock`, `watch`, `parallel` ou `find -exec`, e opções de wrapper com argumento que o guard não conhece;
- refspec forçado no `git push` (`git push origin +main`) e opções globais do Git como `--git-dir`;
- edição de `.claude/settings.json` ou `.claude/hooks/guard.py`, que o guard não protege: o agente pode desligá-lo.
- `.env` lido ou escrito pelo Bash (`cat .env`, `echo x > .env`, `sed -i`): o guard só confere o caminho das ferramentas de edição, e o `deny` de `Read(./.env)`/`Edit(./.env)` vale para as ferramentas de arquivo;
- alvo do `rm` vindo da entrada padrão (`echo / | xargs rm -rf`), de variável que não seja `$HOME` ou `$PWD` (`rm -rf $DIR`), de `~root`, do caminho absoluto do projeto ou de glob com caractere literal que ainda pega tudo (`*e*`, `{a..z}*`);
- comandos destrutivos fora do escopo declarado: `git push --mirror`, `git push origin --delete main` ou `:main`, `git clean -fx` sem `-d`, `git checkout -- .` e `git restore`.

A leitura é heurística, não um parser completo de bash: heredoc, `$'...'` e outras expansões não são interpretados. Como a remoção de comentários também é heurística, o guard inspeciona o texto sem comentários e o texto cru, com `#` lido como palavra comum, e bloqueia se qualquer das leituras achar comando destrutivo. Na leitura crua, um erro de parse, como o apóstrofo de `# it's`, descarta só o que vem depois dele. Isso reduz, sem eliminar, o risco de perder comando atrás de comentário mal lido, e faz um comentário como `true # ; rm -rf /` também bloquear.

## Formatação PostToolUse opt-in

Com `--hooks format` e aprovação, o apply grava `.claude/hooks/format.py` (modo `0700`) e o registra em `.claude/settings.json` para `Edit|Write|MultiEdit`, com timeout de 30 s. O script só usa a stdlib e não acessa a rede. Ignora arquivo fora de `CLAUDE_PROJECT_DIR`, symlink, inexistente ou de extensão alheia ao formatter. Roda, sem shell e com timeout de 20 s, o binário local do projeto: `node_modules/.bin/prettier`, `node_modules/.bin/biome` ou `.venv/bin/ruff` (ou `ruff` no `PATH`). Esse binário é código do projeto e roda a cada edição, com os privilégios da sessão: aprovar o hook é confiar nele. Falha ou timeout saem com exit 1 e não desfazem a edição; o hook nunca bloqueia.

## Riscos residuais

Registrados na revisão adversarial da #14 (permissões e comandos compostos; corridas de filesystem), reproduzidos com sonda e aceitos para a v0.1.0:

- **Permissões:** o `deny` de `rm` recursivo lista quatro grafias (`rm -rf`, `rm -fr`, `rm -r -f`, `rm -f -r`); `rm -Rf`, `rm -rfv` e `rm --recursive --force` dependem do guard, que só bloqueia os alvos acima. O `deny` de `git push` não pega opção global antes do `push`: `git -C . push origin +main` e `git -C . push --force origin main` caem no prompt padrão, não no `deny`; com o guard ativo, o segundo é bloqueado. A checagem de settings existente compara só regras `Bash` de `allow` e reconhece as classes listadas no `docs/CONTRACT.md`; programa fora delas cujo argumento executa comando (`sed`, `awk`, `tar --to-command`, alias do Git) com subcomando ou operando fixo antes do curinga passa. No Claude Code 2.1.358, em sessão real, o `deny` bloqueou `git push --force origin main`, `git push origin main --force`, `cd . && git push --force origin main`, `rm -rf build`, `rm -r -f build`, `git reset --hard HEAD` e a leitura e a escrita de `.env`; `git push origin main` e `npm install left-pad` pararam no `ask`.
- **Formatação:** um arquivo do projeto com hardlink para fora dele é formatado; o `format.py` confere symlink e caminho, não `st_nlink`.
- **Apply com original de vários links:** o planner recusa `st_nlink != 1`, mas o apply não repete a checagem; um hardlink criado entre o plano e o apply faz o `fchmod 0600` do backup mudar o modo do outro nome, e o backup passa a compartilhar o inode com ele.
- **`--recover` com criação nunca publicada:** se o apply morre antes de publicar uma criação e o usuário cria o mesmo caminho depois, o `--recover` relata conflito nele e a transação pendente fica até o usuário mover o arquivo.
- **Escrita in-place depois da retirada:** um processo que já tinha o original aberto e escreve depois da retirada grava no backup, não no alvo, sem aviso. Nada se perde; o salvamento por rename é detectado.
- **Diretório pai movido durante a publicação:** se `.claude/` é movido para fora do alvo entre a abertura do pai e o link, o arquivo é publicado no diretório movido e o rollback trata o pai ausente como ausência, sem conflito. Exige processo concorrente hostil; o apply não é fronteira contra ele.
