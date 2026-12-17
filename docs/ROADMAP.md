# Roadmap

Fonte de verdade: SPECIFICATION.md, em particular §§ 2–7. A preview não equivale ao MVP.

| ID | Entrega | Estado | Aceite |
|---|---|---|---|
| P0 | Scaffold, detector de raiz, planner dry-run | Implementado parcialmente | Testes locais, nenhuma escrita alvo, plano repetível |
| M01 | Inventário seguro | Pendente | Node/Python/genérico, CI, ignores, Git, symlinks, limites e evidências |
| M02 | Templates essenciais | Pendente | CLAUDE.md <=200 linhas; rules com paths; settings conservador |
| M03 | Merge e plano revisável | Pendente | Diffs mínimos, marcadores, conflitos, hashes, nenhum segredo |
| M04 | Apply/backup/rollback | Pendente | Aprovação explícita, precondições, testes de falha, segunda execução sem diff |
| M05 | Guard e formatter | Pendente | Hook PreToolUse exit 2; formatter somente após revisão, orçamento de tempo |
| M06 | Validação e distribuição | Pendente | JSON/YAML, validate --strict, smoke de plugin e marketplace, versão mínima testada |
| M07 | Fixtures e segurança adversarial | Pendente | Já configurado, AGENTS.md, segredos, árvore suja, symlinks, rollback |
| F2 | Domínios e monorepos | Pendente | Terraform/Docker/K8s, Go/Rust/Java, agentes condicionais, verify, MCP opt-in |
| F3 | Manutenção contínua | Pendente | check/update, perfis minimal/team/infra, distribuição, compatibilidade |

## Portão de release MVP

Todos os M01–M07 aceitos. Nenhum apply se a aprovação estiver ausente ou desatualizada. Execução repetida após apply sem alterações gera zero diff. Nenhum valor de segredo no relatório. Validar plugin em Claude Code real e conferir /context, /permissions, /hooks, /mcp e doctor. Verificar as incertezas registradas no final da especificação.
