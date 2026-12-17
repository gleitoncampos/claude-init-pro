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
