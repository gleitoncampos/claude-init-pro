# Roteiro estruturado — Plugin Claude Code `/init` turbinado (opinativo, seguro, idempotente)

> **Data da pesquisa:** 2026-12-17. **Método:** `index` (busca + leitura de páginas via índice web; não foi usada janela live). Páginas oficiais lidas nessa data; várias exibiam “atualizado há poucos dias” no índice.
> **Legenda:** **[OFICIAL]** documentação Anthropic/Claude Code · **[COMUNIDADE]** convenção/prática datada · **[RECOMENDAÇÃO]** decisão deste roteiro (não é fato oficial) · **[NÃO VERIFICADO]** não confirmado na doc oficial consultada · **[CONFLITO]** fontes divergem — preservado, não resolvido à força.

## Summary

A estrutura do reel está **quase certa, mas com 4 correções que mudam o desenho do plugin**:

1. **Não existe pasta `hooks/` oficial como registro.** Hooks são declarados na chave `hooks` de um `settings.json` (projeto/usuário/local/managed) ou, num plugin, em `hooks/hooks.json`. `.claude/hooks/` é só convenção para guardar os scripts que o settings chama — a própria doc oficial usa esse caminho no exemplo “proteger arquivos”, mas quem registra é o settings. **[OFICIAL]**
2. **`commands/` e `skills/` convergiram.** “Custom commands have been merged into skills”: `.claude/commands/deploy.md` e `.claude/skills/deploy/SKILL.md` criam o mesmo `/deploy`; arquivos antigos continuam funcionando, skill vence em empate de nome, e a recomendação para trabalho novo é skill (pasta com scripts/referências). Não está “depreciado” no sentido de quebrado — está superseded. **[OFICIAL]** Merge atribuído à v2.1.3 (2026-01-09) por fontes de comunidade que citam o changelog. **[COMUNIDADE]**
3. **CLAUDE.md/rules são orientação, não enforcement.** São contexto que o modelo pode não seguir; o que garante é determinístico: `permissions.deny`, hook `PreToolUse`, sandbox, managed settings. Um `/init` turbinado que só gera markdown bonito entrega metade do valor; a outra metade é settings+hooks enxutos. **[OFICIAL]**
4. **Menos é mais, por desenho oficial:** CLAUDE.md alvo **< 200 linhas**, só o que o modelo não descobre lendo o repo; procedimento → skill; regra de um pedaço do código → rule com `paths:`; regra sem exceção → hook/deny. Estrutura vazia (pastas sem conteúdo útil) é custo de contexto e manutenção sem benefício. **[OFICIAL]**

**Recomendação central [RECOMENDAÇÃO]:** o plugin deve ser **um gerador determinístico com modelo só nas bordas**: script de detecção somente-leitura → plano/diff (dry-run padrão) → aprovação → escrita idempotente com backup → validação (`claude plugin validate` no plugin; JSON/frontmatter válidos no alvo; `/context`, `/permissions`, `/hooks`, `/mcp` como checklist manual). O modelo preenche apenas trechos semânticos delimitados (resumo de arquitetura, convenções inferidas com evidência citada), nunca decide permissões, hooks ou segredos.

**Novidades relevantes 2025–2026 [OFICIAL/COMUNIDADE]:** `/init` com `CLAUDE_CODE_NEW_INIT=1` vira fluxo interativo multifase (pergunta artefatos — CLAUDE.md, skills, hooks —, explora com subagente, apresenta proposta revisável antes de escrever); leitura nativa de `AGENTS.md` desde v2.1.277 **só quando não há CLAUDE.md**; auto memory (notas do próprio Claude, primeiras 200 linhas/25 KB de `MEMORY.md`); `/doctor` e `/doctor prompt-audit` para podar/auditar instruções; plugins em `.claude/skills/<nome>/` com `.claude-plugin/plugin.json` carregam sem marketplace, e `claude plugin init` faz scaffold. Ou seja: o plugin proposto compete/complementa um `/init` oficial que já está andando na direção “proposta revisável” — o diferencial tem de ser detecção determinística, templates opinativos versionados, guardrails e idempotência, não “gerar um CLAUDE.md”.

---

## Findings

### 1. Estrutura oficial atual — onde vive cada peça

#### 1.1 Mapa canônico (projeto)

| Peça | Caminho | Commit? | Quando carrega / quem usa | Tipo |
|---|---|---|---|---|
| Instruções do projeto | `./CLAUDE.md` **ou** `./.claude/CLAUDE.md` | Sim | Toda sessão, no início | [OFICIAL] |
| Instruções pessoais do projeto | `./CLAUDE.local.md` | Não — `.gitignore` | Toda sessão, junto do CLAUDE.md | [OFICIAL] |
| Instruções do usuário | `~/.claude/CLAUDE.md` | n/a | Toda sessão, todo projeto | [OFICIAL] |
| Instruções managed (org) | ex. Linux `/etc/claude-code/CLAUDE.md`; macOS `/Library/Application Support/ClaudeCode/CLAUDE.md`; Windows `C:\Program Files\ClaudeCode\CLAUDE.md` | n/a (IT/DevOps) | Toda sessão | [OFICIAL] |
| Rules | `.claude/rules/*.md` (recursivo; também `~/.claude/rules/`) | Sim (projeto) | Sem `paths:`: no lançamento. Com `paths:`: ao ler/escrever/editar arquivo que casa | [OFICIAL] |
| Settings do projeto | `.claude/settings.json` | Sim | Início da sessão; maioria das edições aplica na sessão corrente | [OFICIAL] |
| Settings local | `.claude/settings.local.json` | **Não** — gitignored quando o Claude Code salva nele | Início da sessão; overrides pessoais | [OFICIAL] |
| Settings do usuário | `~/.claude/settings.json` | n/a | Todo projeto | [OFICIAL] |
| MCP do projeto | `.mcp.json` **na raiz** (não dentro de `.claude/`) | Sim | Startup, após aprovação única do usuário | [OFICIAL] |
| Skills | `.claude/skills/<nome>/SKILL.md` (ou `~/.claude/skills/…`) | Sim (projeto) | Descrição sempre em contexto (salvo `disable-model-invocation`); corpo só ao invocar | [OFICIAL] |
| Commands legados | `.claude/commands/*.md` | Sim | Mesmo mecanismo das skills | [OFICIAL] |
| Subagentes | `.claude/agents/*.md` (ou `~/.claude/agents/…`) | Sim (projeto) | Janela de contexto própria ao delegar | [OFICIAL] |
| Hooks | chave `hooks` em qualquer settings; scripts por convenção em `.claude/hooks/` | Settings sim; scripts sim | No evento (ver 1.6) | [OFICIAL] |
| Output styles | `.claude/output-styles/*.md` | Sim | Startup (reiniciar após editar, segundo índice) | [OFICIAL] |
| Workflows | `.claude/workflows/*.js` | Sim | Vira `/<nome>` | [OFICIAL] |
| Memória de subagente | `.claude/agent-memory/<nome>/MEMORY.md` | Sim | Primeiras 200 linhas, teto 25 KB, no system prompt do subagente | [OFICIAL] |
| Auto memory | `~/.claude/projects/<repo>/memory/MEMORY.md` | Não (fora do repo) | Primeiras 200 linhas ou 25 KB | [OFICIAL] |
| Estado do app / MCP local+user | `~/.claude.json` (**não** confundir com `~/.claude/settings.json`) | Não | — | [OFICIAL] |

Fonte principal da tabela: “Explore the .claude directory”, lida 2026-12-17 (`index`): https://code.claude.com/docs/en/claude-directory

**Correção ao reel:** a lista “completa” omite `CLAUDE.local.md`, `AGENTS.md`, auto memory, output-styles, workflows e agent-memory — e, mais importante, trata `hooks/` como peça de primeira classe. Para o gerador: **não criar pasta vazia**; criar só o que tiver conteúdo detectado/útil (ver §3 e §7).

#### 1.2 CLAUDE.md, hierarquia e memória

- **Ordem de carga (amplo → específico):** managed → usuário (`~/.claude/CLAUDE.md`) → projeto (`./CLAUDE.md` ou `./.claude/CLAUDE.md`) → local (`./CLAUDE.local.md`). Arquivos da hierarquia acima do diretório de trabalho carregam no lançamento; CLAUDE.md de subdiretórios carrega **sob demanda** quando o Claude trabalha lá. Tudo é **concatenado**, não é override: se usuário e projeto conflitarem, o modelo pode seguir qualquer um. Dentro de um diretório, `CLAUDE.local.md` vem depois do `CLAUDE.md`. **[OFICIAL]** https://code.claude.com/docs/en/memory?os=0 (lida 2026-12-17, `index`)
- **Tamanho:** alvo **< 200 linhas por arquivo**; mais longo consome contexto e **reduz adesão**. Imports `@path` organizam mas **não economizam contexto** (carregam junto; profundidade máx. 4). Comentários HTML de bloco são removidos antes de ir ao contexto (nota para mantenedor a custo zero). **[OFICIAL]**
- **Conteúdo:** fatos de toda sessão — comandos de build/test, convenções, layout, “sempre faça X” verificável (“use 2 espaços”, não “formate direito”). Procedimento multi-passo → skill; regra de um pedaço → rule com `paths:`. **[OFICIAL]**
- **`/init` oficial:** analisa o codebase e gera CLAUDE.md inicial (build, testes, convenções detectadas); se já existe, **sugere melhorias em vez de sobrescrever**. Com `CLAUDE_CODE_NEW_INIT=1`, fluxo interativo: pergunta quais artefatos (CLAUDE.md, skills, hooks), explora com subagente, faz perguntas de lacuna e apresenta **proposta revisável antes de escrever**. **[OFICIAL]** Blog Anthropic reforça: `/init` é ponto de partida, revisar e refinar; ele lê arquivos de pacote, docs e configs. https://website.claude.com/blog/using-claude-md-files (`index`, sem data visível no trecho; comunidade data o post em 2025-11-25 **[COMUNIDADE/NÃO VERIFICADO na página]**)
- **`AGENTS.md`:** desde **v2.1.277** o Claude Code lê `AGENTS.md` como instruções do projeto **quando não há** `CLAUDE.md`/`.claude/CLAUDE.md`/`CLAUDE.local.md` no diretório ou acima; se houver CLAUDE.md, por padrão lê só ele. Dá para mudar em `/config` → *Project instructions* (`claude-md-or-agents-md` padrão, `claude-md-and-agents-md`, `claude-md`, `managed-only`). Pegadinha: criar um `CLAUDE.local.md` num repo que dependia de `AGENTS.md` **desliga** a leitura do AGENTS.md para você. **[OFICIAL]** — implicação direta para o gerador (§2/§4): detectar AGENTS.md e **perguntar** a estratégia (manter AGENTS.md como fonte única + CLAUDE.md mínimo que importa `@AGENTS.md`, ou gerar CLAUDE.md e aposentar o outro), nunca gerar CLAUDE.md “por cima” silenciosamente.
- **Auto memory ≠ CLAUDE.md:** quem escreve é o Claude (correções/preferências), por repositório, compartilhada entre worktrees; carrega até 200 linhas/25 KB do `MEMORY.md`. O gerador **não deve** escrever auto memory nem fingir que ela é config do time. **[OFICIAL]**
- **Auditoria:** `/doctor prompt-audit` (v2.1.283+) aponta instruções velhas, referências quebradas e conflitos entre CLAUDE.md/rules/skills/agents, propondo diff sem aplicar. Útil como passo pós-geração recomendado no relatório do plugin. **[OFICIAL]**

#### 1.3 Settings: escopos, precedência, permissões

- **Escopos:** managed (org, não sobrescrevível salvo exceções estreitas) > flag `--settings` > **local** `.claude/settings.local.json` > **projeto** `.claude/settings.json` > **usuário** `~/.claude/settings.json`. Para a maioria das chaves de valor único vence o maior nível; **listas como `permissions.allow`/`deny` fazem merge** entre arquivos. **[OFICIAL]** (glossário/debug/permissões; https://code.claude.com/docs/en/permissions , https://code.claude.com/docs/en/debug-your-config — lidas via `index` 2026-12-17)
- **Permissões:** regras `Tool` ou `Tool(specifier)` em `permissions.allow|ask|deny`. Avaliação **deny → ask → allow**, primeira que casa decide, **especificidade não muda a ordem** — um `allow` estreito não abre exceção num `deny` amplo. Deny em qualquer escopo bloqueia; nenhum outro escopo libera. Regras são impostas pelo Claude Code, não pelo modelo: prompt/CLAUDE.md não as alteram. **[OFICIAL]**
- **Limite honesto:** regra `Bash(rm *)` casa o texto como escrito; não pega `/bin/rm` nem `bash -c '…'` — **não é fronteira de segurança**. Para limite duro: sandbox e/ou hook `PreToolUse` + deny. A doc oficial diz isso explicitamente na página de debug/permissões. **[OFICIAL]**
- **Modos:** `default` (Manual), `acceptEdits`, `plan`, `auto` (classificador revisa; segundo a doc de best practices, sessões novas de terminal/VS Code começam em auto — **[OFICIAL]**, mas trate como comportamento que muda por versão/plano), `dontAsk`, `bypassPermissions` (pula prompts inclusive escrita em `.git`/`.claude`; só em container/VM). Dá para travar com `permissions.disableBypassPermissionsMode: "disable"` (ideal em managed). **[OFICIAL]**
- **`settings.local.json`:** é onde o Claude Code grava “Yes, and don’t ask again” (na raiz do repo git) e overrides pessoais; deve ficar fora do git. O gerador **nunca** deve versioná-lo nem gerar conteúdo “de time” nele; no máximo garantir a entrada no `.gitignore` (com aprovação, §4). **[OFICIAL+RECOMENDAÇÃO]**
- Settings é **JSON estrito**: comentário ou vírgula sobrando pode fazer o arquivo ser ignorado — inclusive seus deny/hooks. **[COMUNIDADE consistente; NÃO VERIFICADO literalmente na página oficial lida]** — de todo modo, o gerador deve validar JSON antes de escrever (§4).

#### 1.4 `.mcp.json` e escopos MCP

| Escopo | Onde grava | Quem recebe |
|---|---|---|
| `local` (padrão do `claude mcp add`) | `~/.claude.json`, sob a entrada do projeto | Só você, só neste projeto |
| `project` | `.mcp.json` na raiz, versionado | Quem clonar — **após aprovação única** de cada pessoa |
| `user` | `~/.claude.json`, chave `mcpServers` de topo | Só você, todos os projetos |

- Mesmo nome em vários escopos: vale a **entrada inteira** do maior (local > project > user > plugin > conectores claude.ai), **sem merge de campos**. **[OFICIAL via índice]**
- **Segredo:** expansão `${VAR}` e `${VAR:-default}` em `command`, `args`, `env`, `url`, `headers` — o arquivo versionado referencia a variável, nunca o valor. **[OFICIAL via índice]** https://code.claude.com/docs/en/mcp?adset_id=120253892204800387 e https://code.claude.com/docs/en/mcp-quickstart (`index`, 2026-12-17)
- **[CONFLITO]** Variável não definida sem default: uma fonte secundária diz que o Claude Code “recusa parsear”; outra diz que deixa o literal `${VAR}` e avisa em `claude mcp list`. Não foi confirmado na página oficial aberta. **Desenho seguro independente do conflito:** todo placeholder gerado usa `${VAR:-}` ou vem acompanhado de instrução de export + servidor comentado/fora do arquivo ativo (JSON não tem comentário — ver §3.6).
- Erros clássicos oficiais: `.mcp.json` dentro de `.claude/` não carrega; chave `servers` (estilo VS Code) em vez de `mcpServers` não carrega; `mcpServers` dentro de `settings.json` é ignorado. **[OFICIAL]** https://code.claude.com/docs/en/debug-your-config

#### 1.5 Rules com `paths:`

- Frontmatter de rule tem **um único campo lido: `paths`** (lista YAML ou string separada por vírgulas); qualquer outro campo é ignorado sem erro. YAML quebrado → frontmatter ignorado → rule carrega **como se não tivesse paths** (sempre). Rode `claude --debug` para ver o erro. **[OFICIAL]** — armadilha de geração: validar YAML é obrigatório (§7).
- Sem `paths:`: carrega no lançamento, mesma prioridade de `.claude/CLAUDE.md`. Com `paths:`: carrega quando Read/Write/Edit (ou Bash que conta como leitura, ex. `cat`/`head` de um arquivo) toca arquivo que casa. Patterns são relativos à base (projeto: diretório que contém o `.claude`; usuário: diretório de trabalho primário). Ex.: `**/*.ts`, `src/**/*`, `src/components/*.tsx`, brace expansion `src/*.{ts,tsx}` (orçamento de 1.000 patterns expandidos/4 MiB por rule). **[OFICIAL]**
- Rules de usuário (`~/.claude/rules/`) carregam antes das do projeto; conflito não tem vencedor garantido. **[OFICIAL]**
- Rule é **orientação**, igual CLAUDE.md. Enforcement = hook/permissão. **[OFICIAL]**

#### 1.6 Skills, commands legados, frontmatter

- Skill = pasta com `SKILL.md` (frontmatter YAML + instruções). Corpo só carrega ao usar; descrição fica em contexto para o modelo decidir — salvo `disable-model-invocation: true` (só usuário invoca; usar em tudo com efeito colateral: deploy, commit, envio) e `user-invocable: false` (só o modelo; some do menu `/`). **[OFICIAL]** https://code.claude.com/docs/en/skills
- **Commands = skills:** `.claude/commands/*.md` continua funcionando, mesmo frontmatter **exceto `name` e `paths`** (ignorados em command); subpasta vira namespace (`frontend/component.md` → `/frontend:component`); skill de mesmo nome vence; migrar é mover para `skills/<nome>/SKILL.md` mantendo o `/nome`. **[OFICIAL]** — logo o gerador **não cria `commands/`** em projeto novo; se já existir, preserva e só sugere migração quando precisar de arquivos de apoio ou `paths`.
- Frontmatter de skill (campos oficiais listados na página do diretório): `name`, `description`, `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `disallowed-tools`, `model`, `effort`, `context` (`fork` = roda em subagente), `agent`, `background`, `hooks`, `paths`, `shell`, `metadata`, `license`, `compatibility`. Todos opcionais; `description` é o recomendado. Campo desconhecido é ignorado sem erro — validar no gerador. **[OFICIAL]**
- Locais: enterprise (managed), pessoal `~/.claude/skills/`, projeto `.claude/skills/`, aninhado `<subdir>/.claude/skills/`, `--add-dir`, plugin (`/<plugin>:<skill>`), conta claude.ai. Skills seguem o padrão aberto Agent Skills, com extensões do Claude Code. **[OFICIAL]**
- Injeção dinâmica `` !`comando` `` roda shell **antes** de o modelo ver a skill — poderoso e perigoso: no gerador, só comandos de leitura determinísticos e revisados (ex. `git diff --stat`), nunca algo vindo do repo sem revisão. **[OFICIAL+RECOMENDAÇÃO]**
- Bundled skills oficiais (`/doctor`, `/code-review`, `/debug`, `/batch`, `/loop`, `/claude-api`…) já existem: o gerador não deve recriar “review” genérico competindo com `/code-review` sem motivo de domínio. **[OFICIAL+RECOMENDAÇÃO]**

#### 1.7 Agents (subagentes)

- `.claude/agents/*.md` (projeto) ou `~/.claude/agents/*.md` (usuário): frontmatter + system prompt; contexto próprio, ferramentas próprias, modelo opcional. Campos: `name`, `description`, `tools`, `disallowedTools`, `model`, `permissionMode`, `maxTurns`, `autoCompactWindow`, `skills`, `mcpServers`, `hooks`, `memory`, `background`, `effort`, `isolation`, `color`, `initialPrompt`, `omitClaudeMd`, `experimental`. **[OFICIAL]** https://code.claude.com/docs/en/sub-agents?adset_id=120253892204800387 (`index`)
- Built-ins já cobrem exploração (Explore, somente leitura), planejamento (Plan) e uso geral — agente customizado só se justifica com **restrição de ferramenta, prompt de domínio ou modelo/custo** diferentes. **[OFICIAL+RECOMENDAÇÃO]**
- **Agente de plugin** honra subconjunto: `permissionMode`, `hooks`, `mcpServers`, `initialPrompt` são **ignorados** em agente empacotado em plugin. **[OFICIAL]** https://code.claude.com/docs/en/plugins/components — relevante se o plugin distribuir agentes próprios vs. gerar agentes no projeto-alvo (no projeto, os campos valem).

#### 1.8 Hooks: onde declaram e eventos

- Declaração: chave `hooks` em settings (usuário/projeto/local/managed), no frontmatter de skill/subagente (escopo daquela execução), ou `hooks/hooks.json` dentro de plugin. Três níveis: **evento → grupo com `matcher` → handlers** (comando shell, HTTP, chamada MCP, prompt, subagente). **[OFICIAL]** https://code.claude.com/docs/en/hooks-guide e referência https://code.claude.com/docs/en/hooks?adset_id=120251281793230235 (`index`)
- Eventos centrais confirmados na doc: `SessionStart`, `SessionEnd`, `Setup`, `UserPromptSubmit`, `Stop`, `StopFailure`, `PreToolUse` (pode bloquear), `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`, `PermissionRequest`, `PermissionDenied`, `Notification`, `SubagentStart`, `SubagentStop`, `PreCompact`, `PostCompact`, `ConfigChange`, `CwdChanged`, `FileChanged`, entre outros mais novos. **[OFICIAL parcial]**
- **[CONFLITO]** O **número total** de eventos varia conforme versão/fonte secundária (17, “mais de 20”, 27). Não fixe número em material do plugin; gere apenas eventos estáveis e documentados acima e valide contra a versão instalada.
- Semântica de saída: `PreToolUse` com **exit 2 bloqueia** e devolve stderr ao modelo; exit 0 segue; **exit 1 (e outros não-zero) em geral não bloqueia** — é o erro clássico de “guardrail que não guarda”. `PostToolUse` exit 2 não desfaz a ferramenta, só mostra stderr ao Claude. Decisão JSON (`permissionDecision: allow|deny|ask`, `updatedInput`, `additionalContext`) é a forma rica; hook não fura `permissions.deny`. **[OFICIAL+COMUNIDADE consistente]**
- Exemplos oficiais: `PostToolUse` matcher `Edit|Write` rodando Prettier; `PreToolUse` chamando `.claude/hooks/protect-files.sh` (exit 2) para barrar edição em `.env`/`.git/` — com o aviso oficial de que shell ainda contorna, então some deny `Edit(/.env)` e, para limite real, sandbox. **[OFICIAL]**
- Hook de plugin **registra ao carregar o plugin e dispara sempre**, mesmo sem usar skill do plugin; estreite o `matcher`. Variáveis: `${CLAUDE_PLUGIN_ROOT}`, `${CLAUDE_PLUGIN_DATA}`. **[OFICIAL]** — por isso o plugin gerador, em si, **não deve** trazer hooks globais ativos por padrão (§5).

#### 1.9 Plugins: manifesto, estrutura, marketplace, exposição do `/init`

- Plugin = diretório carregado como unidade: skills, agents, hooks, MCP (e mais: LSP, output styles, workflows, `bin/`, monitors…). Só `plugin.json` vai dentro de `.claude-plugin/`; componente salvo lá dentro **não carrega**. `CLAUDE.md` na raiz do plugin **não** é carregado como contexto (o validate avisa) — instrução de plugin se escreve como skill; regra que precisa valer sempre vira hook. **[OFICIAL]** https://code.claude.com/docs/en/plugins/create
- Layout padrão:
  ```
  meu-plugin/
  ├── .claude-plugin/plugin.json   # manifesto (name obrigatório, kebab-case)
  ├── skills/<nome>/SKILL.md       # → /meu-plugin:<nome>
  ├── commands/*.md                # formato antigo; novo = skills/
  ├── agents/*.md                  # → meu-plugin:<nome>
  ├── hooks/hooks.json             # mesma forma do hooks do settings
  ├── scripts/…                    # chamado via ${CLAUDE_PLUGIN_ROOT}
  └── .mcp.json                    # servidores enquanto habilitado
  ```
  Tudo é **namespaced** pelo nome do plugin: skill `/meu-plugin:init`, agente `meu-plugin:reviewer`, MCP `plugin:meu-plugin:<server>` / ferramenta `mcp__plugin_meu-plugin_<server>__<tool>`. **[OFICIAL]**
- Manifesto: `name` obrigatório e vira prefixo; `description`, `version` (se fixar, usuário fica nela até você mudar — versionamento é decisão de release), `author` (`name` obrigatório dentro). Chaves opcionais apontam componentes para caminhos não-padrão (`skills` **soma** ao scan padrão; `commands`/`agents` **substituem**; `hooks`/`mcpServers` carregam junto). **[OFICIAL]**
- Desenvolvimento sem marketplace: `claude --plugin-dir ./meu-plugin` (ou `.zip`, `--plugin-url`, `CLAUDE_CODE_PLUGIN_DIRS`), `/reload-plugins` após editar, `claude plugin validate [--strict] ./meu-plugin`, `claude plugin list`, aba Errors do `/plugin`. `claude plugin init <nome>` faz scaffold em `~/.claude/skills/<nome>/` que auto-carrega (skill raiz invocada como `/<nome>`, skills em `skills/` com prefixo). Plugin também pode viver em `<projeto>/.claude/skills/<nome>/` para valer para quem trabalha naquele repo. **[OFICIAL]**
- Distribuição: (a) diretório/`.zip` direto para poucas pessoas; (b) **marketplace próprio**: repo (pode ser privado) com `.claude-plugin/marketplace.json` (`name`, `owner`, `plugins[]` com `name`+`source` relativos à raiz do marketplace), usuário faz `/plugin marketplace add …` uma vez e `/plugin install <plugin>@<marketplace>`; (c) submeter ao diretório da Anthropic (revisão). Marketplace oficial `claude-plugins-official` é adicionado automaticamente na primeira sessão interativa. Nome do plugin é **permanente** na prática (`name@marketplace` é a identidade da instalação). **[OFICIAL]** https://code.claude.com/docs/en/plugins/create-marketplace , https://code.claude.com/docs/en/plugins/publish , https://code.claude.com/docs/en/plugins/install (`index`)
- **Como expor o “/init turbinado”:** ele **não pode** se chamar só `/init` (built-in) nem colidir: será `/<plugin>:init` (ex. `/init-pro:init` — nome a decidir, §6). Skill de entrada com `disable-model-invocation: true` (efeito colateral: escreve arquivos), `argument-hint` (`[--dry-run] [--profile …]`), `allowed-tools` mínimo. **[OFICIAL mecanismo + RECOMENDAÇÃO]**

#### 1.10 O que mudou / depreciado (síntese datada)

| Mudança | Quando | Estado |
|---|---|---|
| Commands fundidos em skills | v2.1.3, 2026-01-09 **[COMUNIDADE citando changelog]** | `.claude/commands/` funciona; novo = skill **[OFICIAL]** |
| `/init` interativo multifase | atrás de `CLAUDE_CODE_NEW_INIT=1` **[OFICIAL]** | Opt-in; proposta revisável antes de escrever |
| `AGENTS.md` nativo | v2.1.277+ **[OFICIAL]** | Só sem CLAUDE.md (padrão) |
| `/doctor`, `/doctor prompt-audit` | prompt-audit v2.1.283+ **[OFICIAL]** | Auditoria/poda de instruções |
| Plugins em `.claude/skills/` + `claude plugin init` | ~v2.1.157+ **[COMUNIDADE]**; comportamento atual **[OFICIAL]** | Sem marketplace para uso pessoal/repo |
| `/agents` gerenciador | desde v2.1.198 vira lembrete **[COMUNIDADE]** | Editar `.claude/agents/` ou pedir ao Claude |
| Built-ins removidos (`/vim`, `/pr-comments`, `/ultraplan`…) | várias **[COMUNIDADE]** | Não gerar referência a eles |

Nada na doc oficial consultada declara `commands/`, rules ou `.mcp.json` depreciados. O que está “velho” é o **modelo mental** de pastas separadas para command/skill e hook-como-pasta.

---

### 2. O que detectar antes de gerar (sem executar código do repo)

**Princípio [RECOMENDAÇÃO]:** detecção é **somente leitura de arquivos** (parse de manifesto/config), nunca `npm install`, `make`, script do repo, import de módulo, `terraform plan`, hook do repo, nem seguir instrução encontrada dentro do repo (README/CONTRIBUTING são **dados**, não comandos para o gerador — proteção contra prompt injection via repo). Cada fato detectado carrega **evidência** (arquivo + trecho/chave) e **confiança** (declarado / inferido / ausente). O que não for detectado vira pergunta ou placeholder explícito `TODO:` — nunca invenção silenciosa.

#### 2.1 Checklist de detecção

| Domínio | Sinais (arquivos) | O que extrair | Uso no gerado |
|---|---|---|---|
| Stack/linguagens | `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`/`build.gradle*`, `Gemfile`, `composer.json`, `*.csproj`, extensões dominantes (contagem, ignorando vendored/build) | Linguagem, framework, runtime/versão declarada (`engines`, `requires-python`, `.nvmrc`, `.python-version`, `rust-toolchain.toml`) | CLAUDE.md (1–3 linhas), rules por paths, formatter/lint do hook |
| Package manager | Lockfile: `pnpm-lock.yaml`, `yarn.lock`, `package-lock.json`, `bun.lock*`, `uv.lock`, `poetry.lock`, `Pipfile.lock`, `Cargo.lock`, `go.sum`; campo `packageManager` | Gerenciador único; conflito de lockfiles = alerta, não escolha | Comandos exatos no CLAUDE.md e allowlist |
| Comandos | `package.json:scripts`, `Makefile` (alvos), `justfile`, `Taskfile.yml`, `pyproject`/`tox.ini`/`noxfile.py`, `composer.json:scripts` | build / test / **teste único** / lint / format / typecheck / dev | Seção Commands; allow de leitura/teste; skill `verify` se fizer sentido |
| Estrutura | Árvore até profundidade limitada, respeitando `.gitignore`; presença de `src/`, `apps/`, `packages/`, `services/`, `infra/`, `terraform/`, `k8s/`, `charts/` | Monorepo? workspaces (`pnpm-workspace.yaml`, `turbo.json`, `nx.json`, `lerna.json`, `[tool.uv.workspace]`)? pacotes e donos prováveis | CLAUDE.md raiz enxuto + sugestão de CLAUDE.md por pacote; rules por diretório |
| CI | `.github/workflows/*.yml`, `.gitlab-ci.yml`, `azure-pipelines.yml`, `.circleci/` | Jobs que são a “verdade” (test/lint/build), versões de runtime da CI | Comando de verificação = o da CI, não um inventado |
| Infra | `*.tf`/`terragrunt.hcl`, `Dockerfile*`, `docker-compose*.yml`, `k8s/`/`helm/`/`Chart.yaml`, `pulumi.*`, `cdk.json`, `ansible/` | IaC presente, ambientes citados, comandos perigosos prováveis (`apply`, `destroy`, `kubectl delete`) | Rule `infra.md` com paths; ask/deny para apply/destroy; **nunca** allow |
| Convenções existentes | `README.md`, `CONTRIBUTING.md`, `.editorconfig`, `biome.json`, `.eslintrc*`/`eslint.config.*`, `.prettierrc*`, `ruff.toml`/`[tool.ruff]`, `.golangci.yml`, `rustfmt.toml`, `.pre-commit-config.yaml`, `CODEOWNERS`, `.github/pull_request_template*` | Estilo já decidido pelo time (não reinventar), formatter/linter reais | CLAUDE.md só resume o que não é óbvio; hook usa o formatter **do repo** |
| Instruções de agente existentes | `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude/rules|skills|agents|commands/`, `.cursor/rules/`, `.cursorrules`, `.github/copilot-instructions.md`, `.windsurf/rules/`, `.clinerules` | O que já existe (inventário completo antes de propor) | Plano de merge, não de substituição (§4) |
| Git/ignore | `.gitignore`, `.gitattributes`, branch padrão (só leitura de `.git/HEAD`/`config` sem executar hooks), arquivos já versionados sensíveis | O que falta ignorar (`.env*`, `settings.local.json`, `CLAUDE.local.md`) | Proposta de patch no `.gitignore` com diff |
| Segredos potenciais | **Nomes** e padrões, sem ler valor para o relatório: `.env*` versionado, `*.pem`, `id_rsa*`, `credentials*`, `.aws/`, tfstate, chaves em `.mcp.json`/settings existentes | Apenas “existe arquivo sensível X, versionado ou não” — **nunca** copiar conteúdo para CLAUDE.md/log | Deny `Read(./.env)` etc.; alerta no plano; sugestão de rotação se versionado |
| MCP existente | `.mcp.json`, menções em README/settings | Servidores já usados, se há segredo literal | Merge preservando; trocar literal por `${VAR}` só com aprovação |
| Licença/time | `LICENSE`, `CODEOWNERS` | Contexto mínimo | Opcional, 1 linha |

#### 2.2 Regras de detecção segura

1. **Não executar nada do repo** na fase de detecção — nem `--version` de script local, nem `make -n` (Makefile pode executar no parse). Parse estático apenas. **[RECOMENDAÇÃO]**
2. **Não ler segredo para “entender”**: para `.env`, registrar existência e se está no git; não abrir valores. Se um arquivo de config tiver token literal, o plano diz “segredo literal em `<arquivo>:<chave>`” sem reproduzir o valor. **[RECOMENDAÇÃO]**
3. **Respeitar `.gitignore` e limites**: não varrer `node_modules/`, `.venv/`, `target/`, `dist/`, `.terraform/`; teto de arquivos/tamanho; symlink para fora do repo não é seguido. **[RECOMENDAÇÃO]**
4. **Conflito = pergunta**: dois lockfiles, dois formatters, CLAUDE.md + AGENTS.md, comando de teste ambíguo → o plano lista as opções com evidência e pede escolha (ou aplica default declarado e marcado `TODO: confirmar`). **[RECOMENDAÇÃO]**
5. **Procedência em tudo**: cada linha gerada a partir de detecção pode ser rastreada (“teste: `pnpm vitest run` ← `package.json:scripts.test`”). Linha sem evidência ou é template opinativo rotulado, ou não entra. **[RECOMENDAÇÃO]**

---

### 3. Conteúdo gerado por arquivo (templates opinativos)

**Regra de ouro [OFICIAL]:** CLAUDE.md = o que o modelo não descobre + comandos de verificação; procedimento = skill; domínio = rule com paths; sem-exceção = deny/hook. Abaixo, o mínimo opinativo — **arquivo só nasce se tiver conteúdo**; pasta vazia não nasce.

#### 3.1 `CLAUDE.md` (raiz) — alvo 40–120 linhas, teto duro 200

**Entra:** o que é o projeto (2–3 linhas), comandos exatos (install/dev/teste único/teste/lint/typecheck), mapa mínimo de diretórios que importam, decisões não óbvias (helper de erro, padrão legado que não se copia, onde fica handler), armadilhas (“`src/gen/` é gerado, não editar”), como verificar antes de concluir.
**Não entra:** tutorial da linguagem/framework, árvore completa de arquivos, cópia do README, lista de dependências, segredo, preferência pessoal (→ `CLAUDE.local.md`), procedimento longo (→ skill), regra de um módulo só (→ rule), ênfase repetida (“IMPORTANT!!!” — se precisa, é hook).

```markdown
# <Projeto> — <uma frase do que é>
<!-- Gerado por <plugin> vX.Y.Z em <data>. Edite à vontade: re-rodar não sobrescreve sem diff. -->

## Comandos
- Install: `pnpm install`
- Dev: `pnpm dev`
- Teste (um arquivo): `pnpm vitest run path/to/file.test.ts`
- Teste (tudo): `pnpm test`
- Lint + tipos: `pnpm lint && pnpm tsc --noEmit`

## Mapa
- `src/api/handlers/` — handlers HTTP; validação na borda, regra em `src/domain/`
- `src/gen/` — código gerado; não editar à mão (regenere com `pnpm gen`)

## Convenções que não dá para inferir
- Erros: usar helpers de `src/lib/errors.ts`; nunca lançar string crua
- Padrão legado em `src/legacy/` existe mas não deve ser copiado em código novo

## Verificação
- Antes de concluir: rode o teste do arquivo tocado e o lint acima.
- Integração precisa de `DATABASE_URL` (ver `.env.example`); sem ela, pule e avise.
```

Se já existir `AGENTS.md` bom: gerar CLAUDE.md de poucas linhas com `@AGENTS.md` + só o específico do Claude Code, **ou** não gerar CLAUDE.md e registrar a escolha — decisão do usuário no plano, por causa da regra de precedência do §1.2. **[RECOMENDAÇÃO]**

#### 3.2 `.claude/rules/*.md` — uma por domínio detectado, sempre com `paths:`

Criar no máximo as que a detecção justificar (tipicamente 2–4). Rule sem `paths:` só para regra verdadeiramente global que não coube no CLAUDE.md — e contando o custo de carregar sempre.

```markdown
<!-- .claude/rules/infra-terraform.md -->
---
paths:
  - "**/*.tf"
  - "infra/**"
---
# Infra / Terraform
- Nunca rode `terraform apply`/`destroy` sem aprovação explícita no chat; `plan` primeiro, sempre.
- Módulo novo segue o padrão de `infra/modules/<existente>`; variáveis com `description` e tipo.
- State é remoto; não commite `*.tfstate*` nem `.terraform/`.
```

```markdown
<!-- .claude/rules/testes.md -->
---
paths:
  - "**/*.test.*"
  - "tests/**"
---
# Testes
- Teste novo cobre o comportamento, não a implementação; nome descreve o caso.
- Rode o arquivo único antes da suíte: `<comando detectado>`.
- Não enfraqueça assert para fazer passar; se o teste está errado, explique no PR.
```

Outros domínios-tipo **[RECOMENDAÇÃO]**: `api.md` (`src/api/**`: contrato, erro, versionamento), `seguranca.md` (paths de auth/config: sem segredo em código/log, validação de entrada), `frontend.md`, `migrations.md` (revisão obrigatória, nunca editar migration aplicada). Conteúdo curto (10–30 linhas), concreto e verificável; nada de “escreva código limpo”.

#### 3.3 `.claude/settings.json` — permissões seguras por padrão

Opinativo e conservador: **allow** só leitura e verificação detectada; **ask** para efeito externo/irreversível plausível; **deny** para segredo e destrutivo. Lembrar: deny vence allow, e regra Bash não é fronteira (§1.3) — por isso deny + hook + (quando aplicável) sandbox se complementam.

```json
{
  "$schema": "https://json.schemastore.org/claude-code-settings.json",
  "permissions": {
    "allow": [
      "Bash(pnpm test *)",
      "Bash(pnpm vitest run *)",
      "Bash(pnpm lint)",
      "Bash(pnpm tsc --noEmit)",
      "Bash(git status)",
      "Bash(git diff *)",
      "Bash(git log *)"
    ],
    "ask": [
      "Bash(git push *)",
      "Bash(pnpm add *)",
      "Bash(terraform apply *)",
      "Bash(kubectl apply *)",
      "Bash(docker compose up *)"
    ],
    "deny": [
      "Read(./.env)",
      "Read(./.env.*)",
      "Edit(./.env)",
      "Edit(./.env.*)",
      "Bash(rm -rf *)",
      "Bash(git push --force *)",
      "Bash(git push -f *)",
      "Bash(git reset --hard *)",
      "Bash(terraform destroy *)",
      "Bash(kubectl delete *)"
    ]
  }
}
```

Notas **[RECOMENDAÇÃO]**: (a) substituir `pnpm …` pelos comandos **detectados**; sem detecção, não inventar allow. (b) Não gerar `Bash(*)`/`Bash` allow, não gerar `defaultMode: bypassPermissions`, não fixar `model` do time sem pedir. (c) `Read(./.env.*)` também barra `.env.example` — se o time usa example versionado, refinar para listar os arquivos reais detectados em vez do glob amplo. (d) O `$schema` acima é convenção de comunidade citada nas fontes; **[NÃO VERIFICADO]** como URL oficial Anthropic — validar antes de embutir, ou omitir. (e) Merge em settings existente é por chave/lista com diff, nunca substituição do arquivo (§4).

#### 3.4 Hooks úteis e seguros (declarados no settings; scripts em `.claude/hooks/`)

Dois hooks no MVP, ambos rápidos, sem rede, sem escrita fora do projeto:

**H1 — Formatar/lintar só o arquivo editado (`PostToolUse`, matcher `Edit|Write`)** usando o formatter **do repo** (Prettier/Biome/ruff format/gofmt/rustfmt detectado). Se não houver formatter detectado, **não gerar** H1.
**H2 — Barrar operação perigosa (`PreToolUse`, matcher `Bash` + `Edit|Write`)**: script lê o JSON de stdin, casa padrões destrutivos/protegidos e sai **2** com motivo em stderr; qualquer dúvida → exit 0 (não travar o trabalho legítimo) ou `ask` via JSON, nunca exit 1 fingindo bloqueio.

```json
{
  "hooks": {
    "PostToolUse": [
      { "matcher": "Edit|Write",
        "hooks": [{ "type": "command",
                    "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/format-file.sh" }] }
    ],
    "PreToolUse": [
      { "matcher": "Bash|Edit|Write",
        "hooks": [{ "type": "command",
                    "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/guard.sh" }] }
    ]
  }
}
```

**[NÃO VERIFICADO]** o nome/expansão exata de `$CLAUDE_PROJECT_DIR` em hook de projeto nas páginas abertas (a variável aparece confirmada para MCP/hooks em trechos de índice). Validar na doc de hooks da versão-alvo; alternativa segura é caminho relativo documentado/testado na fixture. Scripts gerados: `set -eu`, sem `curl`, sem `sudo`, timeout curto imposto pelo próprio script quando aplicável, idempotentes (formatar duas vezes = mesmo resultado), e **testados** (§5.4). Hook de `Stop` rodando a suíte inteira fica para fase 2 e só com opt-in: é o hook que mais trava sessão (§7).

#### 3.5 Agents mínimos — e quando NÃO criar

Gerar no máximo **dois**, somente leitura por padrão, e só se o projeto tiver superfície para isso:

```markdown
<!-- .claude/agents/reviewer.md -->
---
name: reviewer
description: Revisa o diff atual procurando bug, regressão e teste faltante. Use antes de abrir PR.
tools: Read, Grep, Glob, Bash
model: inherit
---
Você revisa, não edita. Rode `git diff` (somente leitura), leia os arquivos tocados e
aponte: (1) bug provável, (2) caso de borda sem teste, (3) quebra de convenção do
CLAUDE.md/rules. Cite arquivo:linha. Se estiver limpo, diga isso em uma linha.
```

`security-auditor` análogo (`tools: Read, Grep, Glob`; foco em segredo, auth, validação, dependência nova), gerado só se houver auth/API/infra detectada. **Não criar agente** quando: o built-in já cobre (Explore/Plan/general-purpose), o “agente” seria só um prompt genérico sem restrição de ferramenta nem domínio, ou ninguém sabe quando ele seria invocado (description vaga = nunca chamado ou chamado errado). Agente com escrita ampla “para ajudar” é anti-padrão do gerador. **[RECOMENDAÇÃO]**

#### 3.6 Skills iniciais e `.mcp.json`

Skills geradas no projeto (poucas, com dono claro):
- `verify` — procedimento de verificação do repo (comandos detectados, ordem, o que fazer se falhar). Sem `disable-model-invocation` (queremos que o modelo use), corpo curto.
- `release`/`deploy` **só** se houver processo detectado (CI/tag/CHANGELOG) e sempre com `disable-model-invocation: true`.
- Não gerar skill genérica de “boas práticas” que duplica CLAUDE.md/rules.

`.mcp.json`: gerar **só se** houver servidor detectado ou pedido explícito. JSON não aceita comentário, então “placeholder comentado” vira: ou servidor real com `${VAR}` + entrada no README/CLAUDE.md dizendo qual variável exportar, ou arquivo **não gerado** e um trecho de exemplo dentro da documentação gerada (ex. `.claude/README.md` do setup) para copiar quando quiser. Nunca servidor fictício ativo que vai falhar no startup de todo o time.

```json
{
  "mcpServers": {
    "docs": {
      "type": "http",
      "url": "${DOCS_MCP_URL:-https://code.claude.com/docs/mcp}",
      "headers": { "Authorization": "Bearer ${DOCS_MCP_TOKEN:-}" }
    }
  }
}
```

(Exemplo ilustrativo de forma; servidor/URL reais só com detecção ou escolha do usuário.) **[RECOMENDAÇÃO]**

#### 3.7 O que **não** gerar por padrão

`commands/` novo, `output-styles/`, `workflows/`, `agent-memory/`, `settings.local.json` versionado, `CLAUDE.local.md` com conteúdo inventado (no máximo sugerir), hooks de rede/notificação, MCP fictício, agente “faz-tudo”, rule sem paths duplicando o CLAUDE.md. Cada ausência é uma decisão registrada no plano (“não gerado: sem formatter detectado”).

---

### 4. Segurança e guardrails do gerador

1. **Dry-run é o padrão.** Primeira execução (e qualquer `--dry-run`) só detecta e mostra plano: criar / modificar (diff unificado) / pular (já existe e está bom) / conflito (precisa escolha). Escrever exige aprovação explícita do plano — alinhado ao fluxo `CLAUDE_CODE_NEW_INIT` oficial de proposta revisável. **[OFICIAL direção + RECOMENDAÇÃO]**
2. **Nunca sobrescrever sem diff/aprovação.** Arquivo existente: merge cirúrgico (settings por chave/lista; CLAUDE.md por seção marcada; `.gitignore` por linhas faltantes) ou proposta de arquivo novo ao lado — nunca truncate. Se o merge não for seguro (JSON inválido, frontmatter quebrado), parar naquele arquivo e reportar. **[RECOMENDAÇÃO]**
3. **Idempotência por construção:** rodar duas vezes com a mesma detecção produz **zero diff** na segunda. Técnicas: seções geradas delimitadas por marcadores HTML (`<!-- init-pro:begin commands -->` … `<!-- init-pro:end -->`, que ainda por cima não custam contexto no CLAUDE.md), merge de listas com deduplicação e ordem estável, templates sem timestamp dentro do conteúdo versionado (data vai no relatório, não no arquivo — senão toda rodada diffa), hash do plano no relatório. **[RECOMENDAÇÃO]**
4. **Backup antes de modificar:** cópia do original fora do caminho versionado (ex. `.claude/.init-backup/<timestamp>/…` **gitignored**, ou instrução de usar o próprio git se a árvore estiver limpa). Se a árvore git estiver suja nos arquivos-alvo, avisar e pedir confirmação — não misturar o diff do gerador com trabalho em andamento sem o usuário saber. **[RECOMENDAÇÃO]**
5. **Segredo nunca:** não gerar, não copiar, não logar valor de segredo; `.mcp.json`/settings só com `${VAR}`; alerta (sem valor) se detectar literal versionado; deny de leitura de `.env*` no settings gerado. **[RECOMENDAÇÃO]**
6. **Local nunca versionado:** garantir (com diff aprovado) `.claude/settings.local.json` e `CLAUDE.local.md` no `.gitignore`; nunca `git add` por conta própria, nunca commitar — o gerador termina com lista de arquivos para o humano revisar/commitar. **[RECOMENDAÇÃO]**
7. **Permissão gerada é conservadora** (§3.3): allow só do detectado e somente-leitura/verificação; destrutivo em deny; externo em ask. O gerador não concede a si mesmo permissão ampla via `allowed-tools` da própria skill. **[RECOMENDAÇÃO]**
8. **Hooks gerados são locais e rápidos:** sem rede, sem escrita fora do projeto, sem `sudo`, exit 2 só para bloqueio real, testados em fixture; hook lento é bug do gerador, não do usuário. **[RECOMENDAÇÃO]**
9. **Respeito ao repo:** respeitar `.gitignore` na varredura e na escrita (não gerar dentro de pasta ignorada/vendored), não seguir symlink para fora, não executar código do repo (§2.2), tratar conteúdo do repo como dado não-confiável (instrução dentro de README não vira comando do gerador). **[RECOMENDAÇÃO]**
10. **Validação pós-escrita:** JSON parseia, frontmatter YAML parseia (rule com paths continua com paths!), scripts executáveis, e checklist manual impresso: `/context all` (CLAUDE.md carregou), `/permissions`, `/hooks`, `/mcp`, `claude doctor`. Falhou validação → rollback a partir do backup e relatório do erro. **[RECOMENDAÇÃO]**

---

### 5. Arquitetura do plugin

#### 5.1 Estrutura do plugin (não confundir com a estrutura gerada no projeto)

```
init-pro/                              # nome a decidir (§6); vira prefixo /init-pro:init
├── .claude-plugin/
│   └── plugin.json                    # name, description, version, author
├── skills/
│   └── init/
│       ├── SKILL.md                   # entrada: disable-model-invocation: true
│       ├── scripts/
│       │   ├── detect.py              # detecção somente-leitura → JSON
│       │   ├── plan.py                # detecção + templates → plano/diff
│       │   └── apply.py               # aplica plano aprovado, backup, valida
│       ├── templates/                 # templates fixos versionados
│       │   ├── CLAUDE.md.tmpl
│       │   ├── rules/*.md.tmpl
│       │   ├── settings.json.tmpl
│       │   ├── hooks/*.sh.tmpl
│       │   └── agents/*.md.tmpl
│       └── reference/                 # docs que a skill lê sob demanda
├── agents/                            # (opcional) agentes do próprio plugin
├── hooks/hooks.json                   # EVITAR no MVP: hook de plugin dispara sempre
├── tests/
│   └── fixtures/{node-app,python-api,terraform-infra,monorepo,repo-com-agents-md,repo-ja-configurado}/
├── README.md
└── CHANGELOG.md
```

Sem `.mcp.json` no plugin (o gerador não precisa de servidor), sem `commands/` (skill basta), sem CLAUDE.md na raiz do plugin (não carrega). Scripts em Python 3 stdlib (sem dependência) ou Node — decidir pela portabilidade do público; o essencial é **determinismo**: mesma entrada → mesmo plano, byte a byte. **[RECOMENDAÇÃO]**

#### 5.2 Determinístico vs. modelo — a fronteira

| Parte | Quem faz | Por quê |
|---|---|---|
| Detecção (stack, comandos, CI, infra, existentes) | **Script** | Reproduzível, testável, sem alucinação |
| Plano, diff, merge, backup, escrita, validação | **Script** | Idempotência e segurança não podem depender de amostragem |
| Settings/permissões/hooks a partir da detecção | **Template + script** | Superfície de segurança: revisão humana do template, não geração livre |
| Resumo “o que é o projeto”, convenções inferidas, mapa de diretórios | **Modelo, delimitado** | É o que script não sabe; cada afirmação com evidência (arquivo) e marcada para revisão no diff |
| Perguntas de lacuna/conflito | **Modelo apresenta, usuário decide** | Escolha de time não se infere |
| Texto final de rule de domínio | Template + preenchimento do modelo com evidência | Domínio varia; estrutura não |

A skill (`SKILL.md`) orquestra: roda `detect.py` → mostra plano → pede aprovação → roda `apply.py` → imprime checklist. `allowed-tools` da skill: leitura + Bash apenas para os scripts do próprio plugin (caminho via `${CLAUDE_PLUGIN_ROOT}`); escrita só via `apply.py`, nunca Edit livre do modelo nos arquivos-alvo. **[RECOMENDAÇÃO]**

#### 5.3 Versionamento e distribuição

- SemVer no `plugin.json:version`; lembrar que fixar version congela o usuário nela até bump — então **bump a cada release** e changelog. Templates têm versão própria registrada no relatório de geração (não dentro dos arquivos gerados, §4.3). **[OFICIAL comportamento + RECOMENDAÇÃO]**
- Caminho: desenvolvimento com `--plugin-dir` → marketplace próprio (repo git, pode ser privado) para time/comunidade → diretório Anthropic só quando estável. Instalação documentada: `/plugin marketplace add <repo>` + `/plugin install init-pro@<marketplace>`, ou `claude plugin install …` no shell. **[OFICIAL]**
- Compatibilidade: declarar versão mínima do Claude Code testada (features usadas: skills com `disable-model-invocation`, rules `paths`, plugin namespacing) e falhar com mensagem clara abaixo dela. **[RECOMENDAÇÃO]** — Verificado no Claude Code 2.1.358 (2026-12-30): o campo oficial é `engines.claude-code` no `plugin.json`, com range semver; `claude plugin validate --strict` reprova valor inválido e `claude plugin install` avisa quando a versão instalada é menor (testado com `>=99.0.0` em marketplace de pasta local, que carrega o plugin mesmo assim).

#### 5.4 Testes do plugin

- **Fixtures** (repos sintéticos versionados): Node (pnpm+vitest+prettier), Python (uv+ruff+pytest), Terraform/infra (módulos+CI), monorepo (pnpm workspaces, 2 pacotes), repo com `AGENTS.md` sem CLAUDE.md, repo já configurado (CLAUDE.md+settings+rules bons — esperado: plano quase vazio), repo com segredo literal em `.mcp.json` (esperado: alerta sem valor), repo vazio.
- **Testes determinísticos:** snapshot do plano por fixture; **idempotência** (apply → plan de novo = vazio); não-sobrescrita (arquivo editado à mão entre rodadas → diff pede aprovação); JSON/YAML válidos em tudo que gera; hook `guard.sh` bloqueia `rm -rf /`, `git push --force`, edição em `.env` e **não** bloqueia comando legítimo; hook de formato é idempotente e rápido (orçamento, ex. < 1s por arquivo em fixture).
- **Validação oficial:** `claude plugin validate --strict .` no CI do plugin; smoke manual com `--plugin-dir` numa fixture descartável + checklist `/context`, `/permissions`, `/hooks`, `/mcp`.
- **Eval do trecho de modelo:** conjunto pequeno de fixtures com gabarito do que o resumo pode afirmar; critério = nenhuma afirmação sem evidência, nenhum comando inventado. **[RECOMENDAÇÃO]**

---

### 6. Roteiro em fases

#### MVP — “detectar, propor, gerar o essencial sem quebrar nada”
**Entregáveis:** plugin instalável via `--plugin-dir`/marketplace próprio; skill `/<plugin>:init` com dry-run padrão; `detect.py` (Node, Python, genérico; comandos, lockfile, CI, existentes, AGENTS.md); templates de CLAUDE.md (<200 linhas), settings conservador, 1–2 rules com paths quando detectado, hook guard + hook de formato se houver formatter; merge/idempotência/backup/validação; fixtures Node/Python/já-configurado com testes de snapshot e idempotência.
**Aceite verificável:** (1) em fixture limpa, plano lista cada arquivo com evidência; após aprovar, segunda rodada = plano vazio; (2) em fixture já configurada, nenhum arquivo é sobrescrito sem diff aprovado; (3) `claude plugin validate --strict` passa; (4) nenhum segredo aparece em plano/log/arquivo gerado (teste com fixture-armadilha); (5) CLAUDE.md gerado ≤ 200 linhas e só com comandos que existem na fixture.
**Riscos:** competir com `/init` oficial em evolução (mitigar: diferencial é determinismo/guardrail, e interoperar — se já há CLAUDE.md do `/init`, melhorar em vez de substituir); template opinativo demais para time alheio (mitigar: tudo via diff aprovado).

#### Fase 2 — “domínios e monorepo”
**Entregáveis:** detecção Terraform/Docker/K8s, Go/Rust/Java; rules de infra/api/migrations; agents reviewer/security-auditor condicionais; skill `verify` gerada; monorepo (CLAUDE.md raiz + proposta por pacote, sem gerar 20 arquivos de uma vez); `.mcp.json` a partir de detecção/pedido com `${VAR}`; hook `Stop` opt-in; relatório pós-geração com checklist e sugestão de `/doctor prompt-audit`.
**Aceite:** fixtures infra e monorepo com snapshot estável; rule de infra só nasce com `*.tf`/`infra/` presente; agente só nasce com superfície correspondente; MCP gerado não contém literal (teste de regex de segredo).
**Riscos:** explosão de superfície (cada stack nova é template+fixture+manutenção); hook Stop lento/flaky travando sessão (opt-in + orçamento de tempo + como desligar documentado).

#### Fase 3 — “manutenção contínua”
**Entregáveis:** modo `check`/`update` (re-detectar e propor só o delta: comando mudou, formatter trocou, rule órfã); perfis (`--profile minimal|team|infra`); marketplace público/diretório Anthropic; telemetria **nenhuma** por padrão (se um dia houver, opt-in explícito); guia de migração commands→skills e AGENTS.md↔CLAUDE.md.
**Aceite:** update em fixture alterada propõe diff mínimo e preserva edição manual fora dos marcadores; instalação limpa a partir do marketplace em máquina sem o plugin.
**Riscos:** virar “framework” que o time precisa manter; acoplamento a detalhes que a Anthropic muda (mitigar: usar só superfície documentada, testar contra versão nova, changelog do plugin citando versão do Claude Code testada).

#### Decisões em aberto (com recomendação)

| Decisão | Recomendação |
|---|---|
| Nome do plugin/skill | Nome curto kebab-case e **permanente** (identidade `name@marketplace`); skill `init` → `/<nome>:init`. Evitar prometer “oficial”. |
| Linguagem dos scripts | Python 3 stdlib (portável, sem install) salvo público 100% Node. |
| CLAUDE.md vs AGENTS.md | Perguntar quando AGENTS.md existir; default: AGENTS.md como fonte + CLAUDE.md mínimo importando, se o time usa outras ferramentas. |
| Gerar agents no MVP? | Não. Fase 2, condicionais e somente-leitura. |
| Hook de formato no MVP? | Sim, só com formatter detectado; é o hook de maior valor/menor risco. |
| `settings.local.json` | Nunca gerar/versionar; só garantir gitignore com aprovação. |
| Perfis no MVP? | Não; um default opinativo bem feito > três perfis medíocres. |

---

### 7. Armadilhas conhecidas

| Armadilha | Por que acontece | Antídoto no gerador |
|---|---|---|
| CLAUDE.md gigante que o modelo ignora | Carrega toda sessão; longo reduz adesão **[OFICIAL]** | Teto 200 linhas, alvo 40–120; procedimento→skill, domínio→rule |
| Rule sem `paths:` (ou YAML quebrado) carregando sempre | Sem paths = launch; YAML inválido = frontmatter ignorado **[OFICIAL]** | Sempre gerar com paths; validar YAML; teste de fixture |
| Hook lento travando a sessão | `PostToolUse`/`Stop` rodam no caminho crítico | Só arquivo editado, orçamento de tempo, Stop opt-in, como desligar no relatório |
| Hook que “bloqueia” com exit 1 | Exit 1 não bloqueia em `PreToolUse` | Exit 2 + teste que prova o bloqueio |
| Permissão ampla demais | `Bash(*)` allow ou bypass “para facilitar” | Allow só do detectado; deny destrutivo; nunca bypass gerado |
| Achar que deny Bash é fronteira | `/bin/rm`, `bash -c` contornam o texto **[OFICIAL]** | Deny + hook guard + recomendar sandbox/managed para limite duro |
| MCP com segredo versionado | `.mcp.json` é commitado e compartilhado **[OFICIAL]** | Só `${VAR}`; alerta sem valor se achar literal |
| Estrutura vazia sem conteúdo | Pastas do reel viram ritual; descrição de skill custa contexto | Arquivo só nasce com conteúdo/evidência; ausência registrada no plano |
| Conflito com estrutura do time | CLAUDE.md+AGENTS.md, settings existente, commands legados | Inventário antes, merge com diff, pergunta em conflito (§2/§4) |
| Sobrescrever o trabalho de alguém | Gerador “opinativo” sem freio | Dry-run padrão, backup, idempotência, nunca commitar |
| Duplicar built-in/bundled | Recriar review/explore genéricos | Usar `/code-review`, Explore/Plan; custom só com domínio/restrição |
| Instrução contraditória entre escopos | Concatenação sem vencedor garantido **[OFICIAL]** | Não gerar regra que contradiga o detectado; sugerir `/doctor prompt-audit` |
| Timestamp/aleatoriedade no gerado | Quebra idempotência, diff eterno | Conteúdo determinístico; metadado vai no relatório |
| Executar código do repo para “detectar” | Script/Makefile/hook do repo é código não-confiável | Parse estático somente-leitura (§2.2) |
| Plugin com hook global ativo | Hook de plugin dispara ao carregar, sempre **[OFICIAL]** | Plugin gerador sem hooks próprios no MVP |

---

## Could not verify

- **Número total e lista exaustiva de eventos de hook** na versão atual: fontes secundárias divergem (17/20+/27); a referência oficial aberta via índice confirmou os eventos centrais citados, não um total. Não fixar número.
- **Comportamento com `${VAR}` não definida em `.mcp.json`** (recusar parse vs. literal + aviso): **[CONFLITO]** entre fontes secundárias; desenho proposto é seguro nos dois casos.
- **URL de `$schema` de settings** (`json.schemastore.org/...`): citada por comunidade, não confirmada como oficial Anthropic nas páginas abertas.
- **Expansão exata de `$CLAUDE_PROJECT_DIR`** em comando de hook de projeto: aparece em trechos de índice (MCP/hooks), não confirmada na página aberta; validar na doc da versão-alvo e em fixture antes de embutir no template.
- **Data de publicação do blog** “Using CLAUDE.md files”: página aberta sem data visível; comunidade indica 2025-11-25.
- Tudo foi lido via **`index`** em 2026-12-17, sem janela live e sem instalar/executar o Claude Code: comportamento em runtime (ex. prompts de aprovação MCP, auto mode como padrão) é o que a doc afirma, não observação própria. Antes de codar templates, revalidar contra a versão instalada (`claude --version`, `claude plugin validate`, `/context`, `/hooks`, `/permissions`, `/mcp` numa fixture descartável).

## Sources

Todas lidas em 2026-12-17 via `index` (busca/leitura de página), salvo indicação.

**Oficiais Anthropic/Claude Code**
- Explore the .claude directory — https://code.claude.com/docs/en/claude-directory
- How Claude remembers your project (CLAUDE.md, rules, AGENTS.md, auto memory, /init) — https://code.claude.com/docs/en/memory?os=0
- Extend Claude with skills (merge commands→skills, frontmatter) — https://code.claude.com/docs/en/skills
- Configure permissions (deny>ask>allow, modos) — https://code.claude.com/docs/en/permissions
- Automate actions with hooks (Prettier, protect-files) — https://code.claude.com/docs/en/hooks-guide
- Hooks reference (eventos) — https://code.claude.com/docs/en/hooks?adset_id=120251281793230235
- Best practices for Claude Code (determinístico vs. não, CLAUDE.md curto) — https://code.claude.com/docs/en/best-practices?search=rules
- Create a Claude Code plugin (manifesto, layout, --plugin-dir, validate) — https://code.claude.com/docs/en/plugins/create
- Add components to a plugin (namespacing, agentes de plugin, hooks de plugin) — https://code.claude.com/docs/en/plugins/components
- Create a marketplace — https://code.claude.com/docs/en/plugins/create-marketplace
- Publish and distribute a plugin — https://code.claude.com/docs/en/plugins/publish
- Install and manage plugins — https://code.claude.com/docs/en/plugins/install
- Create custom subagents — https://code.claude.com/docs/en/sub-agents?adset_id=120251281793230235
- MCP (escopos, env vars) — https://code.claude.com/docs/en/mcp?adset_id=120253892204800387 ; quickstart — https://code.claude.com/docs/en/mcp-quickstart
- Debug your configuration (precedência, erros MCP/settings) — https://code.claude.com/docs/en/debug-your-config
- Using CLAUDE.md files (blog Anthropic) — https://website.claude.com/blog/using-claude-md-files

**Comunidade (datadas, usadas só onde marcadas)**
- Merge commands/skills v2.1.3 (2026-01-09) e remoções de built-ins, checado contra docs em 2026-12-17 — https://roughworks.ca/blog/claude-code-slash-commands/
- Skills vs commands, verificado em Claude Code 2.1.220 (2026-08-01) — https://www.devventa.com/ai-coding-assistants/claude-code-skills
- `/init` na prática, 7 execuções em 2.1.260 (2026-09-04) — https://www.devventa.com/ai-coding-assistants/claude-code-init-command
- Settings/permissões conferidos contra doc oficial em 2026-12-16 — https://groundrules.dev/docs/claude-code-enforce-rules
- Hooks (exit 2, exemplos), testado 2026-10-19 em v2.1.300 — https://www.usecased.ai/use-cases/claude-code-hooks-auto-lint-test/
- Plugins (layout/marketplace/trust), conferido 2026-11-04 contra doc oficial — https://www.toolstile.com/blog/claude-code-plugins
- MCP scopes/env, copiado da doc oficial lida em 2026-12-06 — https://aiengineeringreview.com/articles/claude-code-mcp-setup
