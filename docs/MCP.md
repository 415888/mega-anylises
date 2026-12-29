# Escolher números por voz com IA (MCP)

O app tem um endereço MCP, o padrão que liga assistentes de IA a outros programas:

```
https://mega-anylises-app.nossamega.workers.dev/mcp
```

A pessoa conecta esse endereço uma vez no assistente e depois fala: "marca 5, 12, 28, 33, 41 e 57".
A voz é do próprio assistente. O app recebe as dezenas, confere e devolve um link que abre a
cartela já marcada. Nada é apostado: a aposta é feita na lotérica ou no site da Caixa.

## Conectar

Não tem login. Quando o assistente perguntar pela autenticação, escolha **sem login**
("No sign-in" ou "No authentication").

| Assistente | Onde colar o endereço | Observações |
|---|---|---|
| Claude | claude.ai → Settings → Connectors → **+ Add** → Add custom connector | Plano grátis aceita um conector. O modo de voz usa os conectores; português está em beta |
| ChatGPT | ChatGPT na web → Plugins → **+** → Add custom MCP server | O modo de voz Live usa plugins; o limite depende do plano |
| Gemini | gemini.google.com → Settings → Connected Apps → Add a custom app | O Google só promete para os EUA e em inglês. Não há confirmação de que funcione no Gemini Live |

As telas são as descritas pelos três serviços em dezembro de 2026.

## Ferramentas

| Nome | O que faz |
|---|---|
| `montar_cartela` | recebe de 1 a 20 dezenas; devolve composição, custo, regras do app, perfil comum, se já saiu e o link |
| `gerar_jogos` | sorteia de 1 a 10 jogos, com dezenas obrigatórias, excluídas e quantidade de ímpares ou primos; com `regra_bonus`, só se a pessoa pedir, cada jogo leva exatamente uma dezena inédita da Mega da Virada. Fica no perfil comum (3 a 5 faixas, até 3 primos, até 2 inéditas), a não ser que a pessoa peça `perfil_comum: false` ou algo que não cabe nele |
| `consultar_resultado` | dezenas de um concurso (sem número, o último da base) |
| `conferir_jogo` | acertos de um jogo num concurso |
| `estatisticas_dezenas` | mais e menos sorteadas e mais atrasadas, em tudo ou num ano |

Todas só leem. O servidor não guarda os jogos e o assistente não vê o Caderno nem os Salvos,
que ficam no aparelho.

## Como funciona

```
voz ──▶ Claude / ChatGPT / Gemini ──POST /mcp──▶ web/mcp/worker.js (Cloudflare)
                                                   ├─ regras: native/wasm/megasena_kernel.wasm
                                                   └─ sorteios: motor/mcp.json
        link #/jogar?d=05-12-… ◀──────────────────┘
          └─▶ abre o app com a cartela marcada
```

- O `/mcp` sai no mesmo Worker do app (`wrangler.jsonc`). Só esse caminho executa código; o resto
  continua sendo arquivo estático.
- As regras são as do kernel C++ em WebAssembly, o mesmo do celular. `pwa construir` gera o
  `motor/mcp.json` com os sorteios, o preço da aposta e as regras fixas.
- `protocolo.js` atende a versão 2026-07-28 do MCP e as que abrem com `initialize`
  (2025-03-26 a 2025-11-25). Sem dependências: o build da Cloudflare não instala nada.
- Os resultados vão até o último concurso do banco publicado. Para atualizar, veja
  "Sorteios novos" em [PWA.md](PWA.md).
- O plano grátis da Cloudflare dá 100.000 pedidos por dia e 10 ms de processador por pedido.

## Testar

```bash
python -m pytest tests/test_mcp.py                    # precisa do Node
python run.py pwa construir --sem-pyodide
npx wrangler dev                                      # http://localhost:8787/mcp
npx @modelcontextprotocol/inspector                   # cliente para chamar as ferramentas à mão
```
