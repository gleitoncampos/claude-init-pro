# Claude Init Pro

Plugin independente para inicializar projetos no Claude Code de forma determinística, revisável e, após conclusão do MVP, idempotente. **Preview de desenvolvimento: escreve no alvo somente após aprovação explícita.** Não é um plugin oficial da Anthropic.

## Executar

Requisitos do motor: Python 3.11+ em Linux/macOS. Nenhuma dependência externa.

```sh
python3 skills/init/scripts/detect.py --root /caminho/do/projeto
python3 skills/init/scripts/detect.py --filesystem --root /caminho/do/projeto
python3 skills/init/scripts/plan.py --root /caminho/do/projeto --dry-run
python3 -m unittest discover -s tests -v
```

Integração Claude Code (validada em runtime no Claude Code 2.1.358, Linux; macOS não testado):

```sh
claude plugin validate --strict /caminho/claude-init-pro
cd /caminho/do/projeto
claude --plugin-dir /caminho/claude-init-pro
```

Na sessão, `/init-pro:init`. Testado no Claude Code 2.1.358 em Linux (Ubuntu 26.04, Python 3.14): `--plugin-dir`, plano dry-run, apply com e sem hooks, guard, format e permissões. Pelo marketplace local (`claude plugin marketplace add` e `claude plugin install`, escopo de projeto), sem `--plugin-dir`, a sessão carregou `/init-pro:init` e apresentou o plano dry-run sem alterar o alvo. Não testado no macOS. Versão mínima do Claude Code: 2.1.358, declarada em `engines` no `plugin.json`.

## Limites da preview

- Inspeção estática de sinais conhecidos na raiz, com limite de leitura por manifesto; não executa comandos do alvo. O planner usa detecção na raiz e verifica regras de ignore para os destinos propostos.
- O relatório opcional `detect.py --filesystem` usa Git para inventário recursivo limitado. Veja [contrato e limites](docs/CONTRACT.md#relatório-de-metadados-do-filesystem-e-git).
- Sugere apenas comandos Node.js declarados por nome; não imprime corpo de scripts, não cria allowlists e não abre MCP ou arquivos de segredo. Os comandos detectados não são automaticamente confiáveis.
- Gera diffs de criação de CLAUDE.md e de uma rule de testes com evidência. Para arquivos existentes, mostra apenas a nova seção gerenciada ou as regras propostas, sem expor o conteúdo anterior. Hash determinístico informativo, não mecanismo de aprovação.
- Settings conservadores aparecem como proposta em Node.js, com allow vazio. As regras de permissão não substituem sandbox. A CLI Python tem [apply experimental para criação e modificação](docs/CONTRACT.md#apply-experimental-para-novos-arquivos), com backup privado e recuperação. O comando do Claude Code expõe esse fluxo e só aplica depois da aprovação do `approval_id`. Os hooks `guard` e `format` são opt-in e foram validados em sessão no Claude Code 2.1.358 (Linux); macOS não testado. Não há garantia de segurança contra mudanças concorrentes no filesystem; usar em fixture/repo local confiável durante desenvolvimento.
- Sem telemetria, sem rede, sem auto-commit no alvo. Distribuído sob a licença MIT ([LICENSE](LICENSE)).

## Documentação

- [Especificação original](docs/SPECIFICATION.md)
- [Roadmap e critérios de aceite](docs/ROADMAP.md)
- [Contrato de inventário e plano](docs/CONTRACT.md)
- [Modelo de ameaças](docs/SECURITY.md)
- [Decisões iniciais](docs/DECISIONS.md)
