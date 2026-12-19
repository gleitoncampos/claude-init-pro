# Claude Init Pro

Plugin independente para inicializar projetos no Claude Code de forma determinística, revisável e, após conclusão do MVP, idempotente. **Preview de desenvolvimento: somente leitura.** Não é um plugin oficial da Anthropic.

## Executar

Requisitos do motor: Python 3.11+ em Linux/macOS. Nenhuma dependência externa.

```sh
python3 skills/init/scripts/detect.py --root /caminho/do/projeto
python3 skills/init/scripts/detect.py --filesystem --root /caminho/do/projeto
python3 skills/init/scripts/plan.py --root /caminho/do/projeto --dry-run
python3 -m unittest discover -s tests -v
```

Integração Claude Code proposta (ainda não validada em runtime):

```sh
claude plugin validate --strict /caminho/claude-init-pro
cd /caminho/do/projeto
claude --plugin-dir /caminho/claude-init-pro
```

Na sessão, `/init-pro:init`. O manifesto de marketplace é preliminar e também precisa de validação na versão instalada. A versão mínima do Claude Code não está estabelecida.

## Limites da preview

- Inspeção estática de sinais conhecidos na raiz, com limite de leitura por manifesto; não executa comandos do alvo. O planner ainda usa detecção na raiz; diante de `.gitignore` existente, o planner pede revisão em vez de propor criação.
- O relatório opcional `detect.py --filesystem` usa Git para inventário recursivo limitado. Veja [contrato e limites](docs/CONTRACT.md#relatório-de-metadados-do-filesystem-e-git).
- Sugere apenas comandos Node.js declarados por nome; não imprime corpo de scripts, não cria allowlists e não lê MCP/settings ou arquivos de segredo. Os comandos detectados não são automaticamente confiáveis.
- Gera diffs de criação de CLAUDE.md e de uma rule de testes quando há evidência e não há bloqueios; preserva instruções existentes. Hash determinístico informativo, não mecanismo de aprovação.
- Settings conservadores aparecem como proposta em Node.js, com allow vazio. As regras de permissão não substituem sandbox. Apply, merge, rollback, hooks e validação em runtime estão pendentes. Não há garantia de segurança contra mudanças concorrentes no filesystem; usar em fixture/repo local confiável durante desenvolvimento.
- Sem telemetria, sem rede, sem auto-commit no alvo. O projeto não tem licença de distribuição definida ainda.

## Documentação

- [Especificação original](docs/SPECIFICATION.md)
- [Roadmap e critérios de aceite](docs/ROADMAP.md)
- [Contrato de inventário e plano](docs/CONTRACT.md)
- [Modelo de ameaças](docs/SECURITY.md)
- [Decisões iniciais](docs/DECISIONS.md)
