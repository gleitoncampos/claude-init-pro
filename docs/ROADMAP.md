# Roadmap

Fonte de verdade técnica: [SPECIFICATION.md](SPECIFICATION.md), especialmente §§ 2–7. A preview não equivale ao MVP.

## Estado atual — 0.1.0-dev

- [x] Estrutura inicial do plugin, marketplace preliminar, detector e planner somente leitura.
- [x] Fixtures e 11 testes unitários locais aprovados no bootstrap.
- [x] Workflow de CI configurado (execução remota deve ser verificada).
- [ ] MVP end-to-end; validação oficial no Claude Code ainda pendente.

## Planejamento por release

Versões são alvos propostos, não releases publicadas. Sem datas ou responsáveis impostos. Os épicos são issues de acompanhamento com checklist; as tarefas têm critérios de aceite, dependências explícitas e Definition of Done. Acompanhe o estado atualizado no [backlog do GitHub](https://github.com/gleitoncampos/claude-init-pro/issues).

| Marco | Épico | Tarefas | Objetivo |
|---|---|---:|---|
| v0.1.0 — MVP seguro e determinístico | [#2](https://github.com/gleitoncampos/claude-init-pro/issues/2) | 13 | Entregar um fluxo end-to-end seguro, com dry-run como padrão, apply explícito e validação oficial. |
| v0.2.0 — Domínios e monorepos | [#1](https://github.com/gleitoncampos/claude-init-pro/issues/1) | 5 | Expandir stacks e artefatos condicionais sem comprometer os invariantes do MVP. |
| v0.3.0 — Manutenção contínua | [#3](https://github.com/gleitoncampos/claude-init-pro/issues/3) | 4 | Manter e atualizar configurações, melhorar usabilidade e consolidar distribuição pública. |

Prioridade: P0 = bloqueador de release; P1 = entrega essencial da fase; P2 = evolução planeada. Todas as entregas do gate precisam estar concluídas para fechar seu épico, salvo mudança explícita de escopo. Dependências efetivas em cada issue. Desenvolvimento: branches curtas, PR vinculado, testes e revisão adversarial; não aplicar configurações no alvo sem aprovação do plano.

## v0.1.0 — MVP seguro e determinístico

Épico: [#2](https://github.com/gleitoncampos/claude-init-pro/issues/2). Entregar um fluxo end-to-end seguro, com dry-run como padrão, apply explícito e validação oficial.

| ID | Issue / entrega | Prioridade | Depende de |
|---|---|---|---|
| M01A | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4) Contrato de inventário e plano versionado | P0 | — |
| M01B | [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) Inventário seguro de Git e filesystem | P0 | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4) |
| M01C | [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6) Detectores Node.js, Python e comandos declarados | P0 | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4), [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) |
| M01D | [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) Detectar CI, convenções e instruções de agentes existentes | P0 | [#4](https://github.com/gleitoncampos/claude-init-pro/issues/4), [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) |
| M02A | [#8](https://github.com/gleitoncampos/claude-init-pro/issues/8) Templates essenciais e conteúdo semântico com evidências | P0 | [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6), [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) |
| M02B | [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9) Templates de settings e política de permissões conservadora | P0 | [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6), [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) |
| M03 | [#10](https://github.com/gleitoncampos/claude-init-pro/issues/10) Planner: diffs, merge conservador e idempotência | P0 | [#8](https://github.com/gleitoncampos/claude-init-pro/issues/8), [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9) |
| M04 | [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) Apply transacional, backup, validação e rollback | P0 | [#10](https://github.com/gleitoncampos/claude-init-pro/issues/10) |
| M05A | [#13](https://github.com/gleitoncampos/claude-init-pro/issues/13) Hook guard PreToolUse opt-in por plano | P1 | [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9), [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) |
| M05B | [#12](https://github.com/gleitoncampos/claude-init-pro/issues/12) Hook de formatação PostToolUse condicionado a formatter | P1 | [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7), [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) |
| M07 | [#14](https://github.com/gleitoncampos/claude-init-pro/issues/14) Suite de regressão, snapshots e segurança adversarial | P0 | [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11), [#13](https://github.com/gleitoncampos/claude-init-pro/issues/13), [#12](https://github.com/gleitoncampos/claude-init-pro/issues/12) |
| M06A | [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15) Validação oficial e smoke test do plugin/marketplace | P0 | [#14](https://github.com/gleitoncampos/claude-init-pro/issues/14) |
| M06B | [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) Definir licença, política de contribuição e release v0.1.0 | P0 | [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15) |

## v0.2.0 — Domínios e monorepos

Épico: [#1](https://github.com/gleitoncampos/claude-init-pro/issues/1). Expandir stacks e artefatos condicionais sem comprometer os invariantes do MVP.

| ID | Issue / entrega | Prioridade | Depende de |
|---|---|---|---|
| F2A | [#18](https://github.com/gleitoncampos/claude-init-pro/issues/18) Detecção de Terraform, Docker, Kubernetes, Go, Rust e Java | P1 | [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) |
| F2B | [#19](https://github.com/gleitoncampos/claude-init-pro/issues/19) Inventário de monorepo e propostas por pacote | P1 | [#18](https://github.com/gleitoncampos/claude-init-pro/issues/18) |
| F2C | [#20](https://github.com/gleitoncampos/claude-init-pro/issues/20) Rules de domínio, agentes condicionais e skill verify | P1 | [#18](https://github.com/gleitoncampos/claude-init-pro/issues/18), [#19](https://github.com/gleitoncampos/claude-init-pro/issues/19) |
| F2D | [#17](https://github.com/gleitoncampos/claude-init-pro/issues/17) MCP opt-in com placeholders seguros | P1 | [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) |
| F2E | [#21](https://github.com/gleitoncampos/claude-init-pro/issues/21) Hook Stop opt-in e relatório pós-geração | P2 | [#20](https://github.com/gleitoncampos/claude-init-pro/issues/20), [#17](https://github.com/gleitoncampos/claude-init-pro/issues/17) |

## v0.3.0 — Manutenção contínua

Épico: [#3](https://github.com/gleitoncampos/claude-init-pro/issues/3). Manter e atualizar configurações, melhorar usabilidade e consolidar distribuição pública.

| ID | Issue / entrega | Prioridade | Depende de |
|---|---|---|---|
| F3A | [#22](https://github.com/gleitoncampos/claude-init-pro/issues/22) Modos check/update com diffs mínimos | P1 | [#21](https://github.com/gleitoncampos/claude-init-pro/issues/21) |
| F3B | [#23](https://github.com/gleitoncampos/claude-init-pro/issues/23) Perfis minimal/team/infra versionados | P2 | [#22](https://github.com/gleitoncampos/claude-init-pro/issues/22) |
| F3C | [#24](https://github.com/gleitoncampos/claude-init-pro/issues/24) Guias e fluxo de migração de configurações legadas | P2 | [#22](https://github.com/gleitoncampos/claude-init-pro/issues/22) |
| F3D | [#25](https://github.com/gleitoncampos/claude-init-pro/issues/25) Distribuição pública estável, compatibilidade e manutenção | P1 | [#23](https://github.com/gleitoncampos/claude-init-pro/issues/23), [#24](https://github.com/gleitoncampos/claude-init-pro/issues/24) |

## Caminho crítico inicial

[#4](https://github.com/gleitoncampos/claude-init-pro/issues/4) Contrato → [#5](https://github.com/gleitoncampos/claude-init-pro/issues/5) Inventário → [#6](https://github.com/gleitoncampos/claude-init-pro/issues/6) e [#7](https://github.com/gleitoncampos/claude-init-pro/issues/7) Detectores → [#8](https://github.com/gleitoncampos/claude-init-pro/issues/8) e [#9](https://github.com/gleitoncampos/claude-init-pro/issues/9) Templates → [#10](https://github.com/gleitoncampos/claude-init-pro/issues/10) Planner → [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) Apply → [#13](https://github.com/gleitoncampos/claude-init-pro/issues/13) e [#12](https://github.com/gleitoncampos/claude-init-pro/issues/12) Hooks → [#14](https://github.com/gleitoncampos/claude-init-pro/issues/14) Testes adversariais → [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15) Validação real → [#16](https://github.com/gleitoncampos/claude-init-pro/issues/16) Release MVP.

## Portão de release MVP

- Nenhum apply se a aprovação estiver ausente, adulterada ou desatualizada.
- Execução repetida após apply sem alterações gera zero diff; preservação de arquivos existentes e edições manuais.
- Nenhum valor de segredo em logs, diffs ou arquivos gerados; nunca executar código durante detecção.
- CLAUDE.md ≤ 200 linhas, comandos apenas com evidência, rules condicionais e settings conservadores.
- Testes unitários, snapshots, adversariais e CI aprovados; validar plugin real e conferir /context, /permissions, /hooks, /mcp e doctor.
- Verificar incertezas registradas na especificação, documentar riscos residuais, licença escolhida pelo mantenedor e versão mínima testada.

## Milestones nativas do GitHub

Os três marcos de release acima são os títulos propostos para milestones nativas, sem datas de vencimento. Os épicos servem de acompanhamento independente. A associação nativa pode ser conferida na [página de milestones](https://github.com/gleitoncampos/claude-init-pro/milestones); cada tarefa pertence ao marco do respectivo épico.
