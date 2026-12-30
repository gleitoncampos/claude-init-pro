# Decisões iniciais (propostas)

- Nome do repositório `claude-init-pro`, plugin `init-pro`, skill `init`, distribuição pública desde o início (decisão do mantenedor).
- Python >=3.11 por tomllib; biblioteca padrão em runtime; CI em três versões.
- Preview 0.1.0-dev somente leitura; não simular apply. Separar detector/planner/applier/validator; a skill orquestra, não edita livremente o alvo.
- Documentação do projeto em português; código e identificadores em inglês.
- Não criar hooks ativos do próprio plugin, MCP ativo, agentes genéricos ou commands legados.
- Licença MIT, escolhida pelo mantenedor em 2026-12-23 e confirmada em 2026-12-30; o titular do `LICENSE` não muda.
- Versão mínima do Claude Code: 2.1.358, única testada, decidida pelo mantenedor em 2026-12-30 e declarada em `engines.claude-code` (`>=2.1.358`) no `plugin.json`.
- Compatibilidade da 0.1.0, decidida pelo mantenedor em 2026-12-30: publicar declarando sessão real do Claude Code só no Linux; macOS coberto só pelos testes automáticos do CI.
- Identidade da release, decidida pelo mantenedor em 2026-12-30: `author` em `plugin.json` e `owner` em `marketplace.json` são `Gleiton Campos` com `url` `https://github.com/gleitoncampos`, sem email. Nomes `init-pro` (plugin) e `claude-init-pro` (marketplace) mantidos.
