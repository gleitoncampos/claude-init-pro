# Contrato de inventário e plano v1

`detect.py` produz o inventário. `plan.py --dry-run` produz um plano que contém esse inventário. O contrato Python e os validadores ficam em `skills/init/scripts/contract.py`. A versão 1 é somente leitura e mantém o formato JSON da preview.

## Inventário

| Campo | Conteúdo |
|---|---|
| `schema_version` | Inteiro `1` |
| `facts` | Registros com `kind`, `value`, `evidence` e `confidence`. Tipos aceitos são `stack`, `package_manager_signal` e `project_signal`. A preview emite confiança `declared`. |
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

O plano inclui `schema_version`, `mode` igual a `dry-run`, `apply_available` igual a `false`, `inventory`, `actions` e `plan_sha256`. Cada ação tem `action` e `path`. A ação `propose_create` exige `diff`. As ações `review`, `skip` e `deferred` exigem `reason`.

```json
{"action":"review","path":"CLAUDE.md","reason":"Existing instructions, ignore configuration or conflicts require manual review; no overwrite proposed."}
```

O SHA-256 usa os bytes UTF-8 do plano sem `plan_sha256`. O JSON canônico ordena chaves, preserva a ordem das listas, elimina espaços de formatação e mantém Unicode sem escapes desnecessários. A saída da CLI é formatada para leitura. Cópias do projeto com as mesmas evidências e ações produzem o mesmo hash mesmo em diretórios absolutos diferentes.

## Aprovação futura

O hash identifica o conteúdo do plano. O protocolo de apply da [#11](https://github.com/gleitoncampos/claude-init-pro/issues/11) deve exigir aprovação explícita vinculada à revisão do plano, à identidade do alvo, às precondições e à escolha de hooks. O apply deve revalidar esses vínculos antes da primeira escrita. Dois alvos de conteúdo idêntico podem compartilhar o hash e exigem aprovações próprias. A preview não gera nem consome aprovações.
