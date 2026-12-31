# Roadmap

Fonte de verdade técnica: [SPECIFICATION.md](SPECIFICATION.md), especialmente §§ 2–7. A preview não equivale ao MVP.

## Estado atual — 0.1.0

- [x] Estrutura inicial do plugin, marketplace preliminar, detector e planner somente leitura.
- [x] Fixtures e 11 testes unitários locais aprovados no bootstrap.
- [x] Workflow de CI configurado para Python 3.11, 3.12 e 3.13.
- [x] Fluxo Node.js validado em sessão real do Claude Code no Linux (dry-run, apply aprovado, segunda execução sem alterações; hooks `guard` e `format` aplicados e disparados pelo marketplace local; em 3 sessões sem apply com Claude Haiku, 3/3 replanejaram com `--hooks` antes do preflight sem intervenção, e, com a regra de mostrar o novo plano no texto e perguntar, 3/3 o escreveram no texto antes do preflight, com os hooks resumidos e sem o diff deles); Python, projetos já configurados e recuperação após interrupção só por testes automáticos; macOS só com testes automáticos no CI.

## Planejamento por release

As [milestones do GitHub](https://github.com/gleitoncampos/claude-init-pro/milestones) representam versões planejadas, ainda não publicadas. Sem datas ou responsáveis impostos. Os épicos são issues de acompanhamento com checklist; as tarefas têm critérios de aceite, dependências explícitas e Definition of Done. Acompanhe o estado atualizado no [backlog do GitHub](https://github.com/gleitoncampos/claude-init-pro/issues).

| Marco | Épico | Tarefas | Objetivo |
|---|---|---:|---|
| [v0.1.0 — MVP seguro e determinístico](https://github.com/gleitoncampos/claude-init-pro/milestone/1) | [#2](https://github.com/gleitoncampos/claude-init-pro/issues/2) | 16 | Entregar um fluxo end-to-end seguro, com dry-run como padrão, apply explícito e validação oficial. |
| [v0.2.0 — Domínios e monorepos](https://github.com/gleitoncampos/claude-init-pro/milestone/2) | [#1](https://github.com/gleitoncampos/claude-init-pro/issues/1) | 5 | Expandir stacks e artefatos condicionais sem comprometer os invariantes do MVP. |
| [v0.3.0 — Manutenção contínua](https://github.com/gleitoncampos/claude-init-pro/milestone/3) | [#3](https://github.com/gleitoncampos/claude-init-pro/issues/3) | 4 | Manter e atualizar configurações, melhorar usabilidade e consolidar distribuição pública. |

Prioridade: P0 = bloqueador de release; P1 = entrega essencial da fase; P2 = evolução planeada. Todas as entregas do gate precisam estar concluídas para fechar seu épico, salvo mudança explícita de escopo. Dependências efetivas em cada issue. Toda aplicação de configurações no alvo exige aprovação do plano.

## v0.1.0 — MVP seguro e determinístico

Épico: [#2](https://github.com/gleitoncampos/claude-init-pro/issues/2). Entregar um fluxo end-to-end seguro, com dry-run como padrão, apply explícito e validação oficial.

| ID | Issue / entrega | Prioridade | Depende de |
|---|---|---|---|
| M00 | [#26](https://github.com/gleitoncampos/claude-init-pro/issues/26) Smoke antecipado da preview no Claude Code | P0 | — |
| M00B | [#28](https://github.com/gleitoncampos/claude-init-pro/issues/28) Decidir licença e identidade da primeira release | P0 | — |
| M01A | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4) Contrato de inventário e plano versionado | P0 | — |
| M01B | [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) Inventário seguro de Git e filesystem | P0 | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4) |
| M01C | [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6) Detectar Node.js e comandos declarados | P0 | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4), [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) |
| M01D | [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) Detectar CI, convenções e instruções de agentes existentes | P0 | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4), [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) |
| M01E | [#27](https://github.com/gleitoncampos/claude-init-pro/issues/27) Detecção Python e validação da cobertura genérica | P0 | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4), [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) |
| M02A | [#8](https://github.com/gleitoncampos/claude-init-pro/issues/8) Templates essenciais e conteúdo semântico com evidências | P0 | [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6), [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) |
| M02B | [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9) Templates de settings e política de permissões conservadora | P0 | [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6), [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) |
| M03 | [#10](https://github.com/gleitoncampos/claude-init-pro/issues/10) Planner: diffs, merge conservador e idempotência | P0 | [#8](https://github.com/gleitoncampos/claude-init-pro/issues/8), [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9) |
| M04 | [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) Apply transacional, backup, validação e recuperação após falha ou interrupção | P0 | [#10](https://github.com/gleitoncampos/claude-init-pro/issues/10) |
| M05A | [#13](https://github.com/gleitoncampos/claude-init-pro/issues/13) Hook guard PreToolUse opt-in por plano | P1 | [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9), [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) |
| M05B | [#12](https://github.com/gleitoncampos/claude-init-pro/issues/12) Hook de formatação PostToolUse condicionado a formatter | P1 | [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7), [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) |
| M07 | [#14](https://github.com/gleitoncampos/claude-init-pro/issues/14) Suite de regressão, snapshots e segurança adversarial | P0 | [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11), [#13](https://github.com/gleitoncampos/claude-init-pro/issues/13), [#12](https://github.com/gleitoncampos/claude-init-pro/issues/12), [#27](https://github.com/gleitoncampos/claude-init-pro/issues/27) |
| M06A | [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15) Validação oficial e smoke test do plugin/marketplace em Linux e macOS | P0 | [#14](https://github.com/gleitoncampos/claude-init-pro/issues/14), [#26](https://github.com/gleitoncampos/claude-init-pro/issues/26) |
| M06B | [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) Preparar documentação e publicar v0.1.0 | P0 | [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15), [#28](https://github.com/gleitoncampos/claude-init-pro/issues/28) |


### Sequência de validação

1. **Primeiro fluxo completo com Node.js.** O aceite da [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6) libera templates e settings. Usar uma fixture descartável com `package.json`, lockfile, scripts de teste e formatter declarado. Detectar esses sinais sem executar scripts do projeto. O dry-run de `/init-pro:init` apresenta evidências e diffs para `CLAUDE.md`, rules, settings e hooks aplicáveis. Aplicar somente após aprovação do plano, com aprovação explícita para ativar hooks.
2. **Validar reaplicação e recuperação na fixture Node.js.** Verificar os artefatos e mudanças esperadas na primeira aplicação. Na segunda execução, sem alterações no alvo, exigir zero mudanças pendentes e zero conflitos. Cobrir formatter declarado e recusa de ativação do hook. Interromper o apply durante a escrita e verificar que a recuperação preserva edições posteriores.
3. **Completar a matriz da v0.1.0.** Após o fluxo Node.js, validar a cobertura Python da [#27](https://github.com/gleitoncampos/claude-init-pro/issues/27) e projetos já configurados, rodar os testes adversariais e verificar a instalação pelo marketplace.

## v0.2.0 — Domínios e monorepos

Épico: [#1](https://github.com/gleitoncampos/claude-init-pro/issues/1). Expandir stacks e artefatos condicionais sem comprometer os invariantes do MVP.

| ID | Issue / entrega | Prioridade | Depende de |
|---|---|---|---|
| F2A | [#18](https://github.com/gleitoncampos/claude-init-pro/issues/18) Detecção de Terraform, Docker, Kubernetes, Go, Rust e Java | P1 | [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) |
| F2B | [#19](https://github.com/gleitoncampos/claude-init-pro/issues/19) Inventário de monorepo, propostas por pacote e medição em fixture grande | P1 | [#18](https://github.com/gleitoncampos/claude-init-pro/issues/18) |
| F2C | [#20](https://github.com/gleitoncampos/claude-init-pro/issues/20) Rules de domínio, agentes condicionais e skill verify | P1 | [#18](https://github.com/gleitoncampos/claude-init-pro/issues/18), [#19](https://github.com/gleitoncampos/claude-init-pro/issues/19) |
| F2D | [#17](https://github.com/gleitoncampos/claude-init-pro/issues/17) MCP opt-in com placeholders seguros | P1 | [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) |
| F2E | [#21](https://github.com/gleitoncampos/claude-init-pro/issues/21) Hook Stop opt-in e relatório pós-geração | P2 | [#20](https://github.com/gleitoncampos/claude-init-pro/issues/20), [#17](https://github.com/gleitoncampos/claude-init-pro/issues/17) |

## v0.3.0 — Manutenção contínua

Épico: [#3](https://github.com/gleitoncampos/claude-init-pro/issues/3). Manter e atualizar configurações, melhorar usabilidade e consolidar distribuição pública.

| ID | Issue / entrega | Prioridade | Depende de |
|---|---|---|---|
| F3A | [#22](https://github.com/gleitoncampos/claude-init-pro/issues/22) Modos check/update com diffs mínimos e saída de check para CI | P1 | [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) |
| F3B | [#23](https://github.com/gleitoncampos/claude-init-pro/issues/23) Perfis minimal/team/infra versionados | P2 | [#22](https://github.com/gleitoncampos/claude-init-pro/issues/22) |
| F3C | [#24](https://github.com/gleitoncampos/claude-init-pro/issues/24) Guias e fluxo de migração de configurações legadas | P2 | [#22](https://github.com/gleitoncampos/claude-init-pro/issues/22) |
| F3D | [#25](https://github.com/gleitoncampos/claude-init-pro/issues/25) Distribuição pública estável, compatibilidade e manutenção | P1 | [#23](https://github.com/gleitoncampos/claude-init-pro/issues/23), [#24](https://github.com/gleitoncampos/claude-init-pro/issues/24) |

## Critérios de conclusão por fase

- **v0.1.0** exige o cumprimento integral do [portão de release do MVP](#portão-de-release-mvp).
- **v0.2.0** depende do MVP estável. As fixtures de infraestrutura e monorepo devem produzir snapshots estáveis e preservar a idempotência. Medir o inventário em uma fixture grande e explicitar quando os limites deixarem pacotes fora do escopo. Rules, agentes e skills exigem evidências. MCP e o hook Stop exigem adesão explícita. Verificar ausência de segredos literais no MCP, limite de tempo do hook e relatório pós-geração.
- **v0.3.0** depende da conclusão da v0.2.0. Verificar a saída JSON versionada e os códigos de saída de check para CI, diffs mínimos em update, preservação de edições manuais, testes e documentação dos três perfis, migração sem perdas e instalação limpa pelo marketplace. Registrar a compatibilidade testada e manter a telemetria desativada por padrão.

## Caminho crítico inicial

A cobertura Python e genérica da [#27](https://github.com/gleitoncampos/claude-init-pro/issues/27) depende do contrato e do inventário e entra na matriz da [#14](https://github.com/gleitoncampos/claude-init-pro/issues/14). A decisão de licença e identidade da [#28](https://github.com/gleitoncampos/claude-init-pro/issues/28) pode começar imediatamente e é pré-requisito da publicação na [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16).

O smoke da preview em [#26](https://github.com/gleitoncampos/claude-init-pro/issues/26) pode começar em paralelo à [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4). Seu resultado é pré-requisito da validação do MVP completo em [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15). Ao concluir os primeiros templates, settings e hooks, validar cada artefato no Claude Code e registrar a versão e o resultado na issue correspondente. Repetir o fluxo integrado na validação do marketplace.

[#4](https://github.com/gleitoncampos/claude-init-pro/issues/4) Contrato → [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) Inventário → [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6) e [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) Detectores → [#8](https://github.com/gleitoncampos/claude-init-pro/issues/8) e [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9) Templates → [#10](https://github.com/gleitoncampos/claude-init-pro/issues/10) Planner → [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) Apply → [#13](https://github.com/gleitoncampos/claude-init-pro/issues/13) e [#12](https://github.com/gleitoncampos/claude-init-pro/issues/12) Hooks → [#14](https://github.com/gleitoncampos/claude-init-pro/issues/14) Testes adversariais → [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15) Validação real → [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) Release MVP.

## Portão de release MVP

- Fluxo validado com Node.js, Python e fixtures de projetos já configurados.
- A aprovação vincula a revisão do plano, o alvo, as precondições e a ativação de hooks. O hash canônico permanece portável. Recusar a aplicação antes de escrever se a aprovação for inválida ou pertencer a outro alvo, mesmo com conteúdo idêntico.
- Após interrupção do apply, detectar a operação incompleta e permitir recuperação verificável que preserve edições posteriores.
- Execução repetida após apply sem alterações gera zero diff; preservação de arquivos existentes e edições manuais.
- Nenhum valor de segredo em logs, diffs ou arquivos gerados; nunca executar código durante detecção.
- CLAUDE.md ≤ 200 linhas, comandos apenas com evidência, rules condicionais e settings conservadores.
- Testes unitários, snapshots, adversariais e CI aprovados; validar plugin real e conferir /context, /permissions, /hooks, /mcp e doctor.
- Verificar incertezas registradas na especificação, documentar riscos residuais, licença escolhida pelo mantenedor e versões do Claude Code testadas em Linux (sessão real) e macOS (testes automáticos no CI, por decisão do mantenedor em 2026-12-30).

## Governança do desenvolvimento

- Use uma branch curta por issue e vincule o pull request à issue correspondente.
- Exija testes automatizados aprovados e revisão adversarial antes do merge. Nunca faça merge automático de código sem validação.
- Siga Conventional Commits, atualize o [changelog](../CHANGELOG.md) quando aplicável e adote SemVer nas releases.
- Nunca versione credenciais ou segredos. Siga o [modelo de ameaças](SECURITY.md).
- Licença MIT, escolhida pelo mantenedor em 2026-12-23.
