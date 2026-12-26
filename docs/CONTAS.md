# Contas e administrador

No app publicado, a pessoa pode criar uma conta (usuário e senha, sem e-mail). Caderno e Salvos
passam a ficar no servidor e aparecem em todos os aparelhos dela. Sem conta, nada muda: os jogos
ficam só no aparelho.

- **Cada pessoa vê só os próprios jogos.** O servidor descobre a conta pela sessão, nunca por um
  número enviado pelo app.
- **Um só administrador**, garantido pelo banco. Ele vê os jogos de todos, juntos (dezenas mais
  escolhidas, jogos iguais entre pessoas) e por pessoa, só para leitura.
- Quem cria a conta aceita um aviso dizendo isso. A data do aceite fica gravada.

## Ativar o administrador (uma vez, depois do merge)

1. No painel da Cloudflare: **Workers & Pages → mega-anylises-app → Settings → Variables and
   Secrets → Add**. Tipo **Secret**, nome `CODIGO_ADMIN`, valor com 16 caracteres ou mais.
   Guarde esse valor: ele também recupera a senha do administrador.
2. No app: **Mais → Entrar → Criar conta**.
3. Na tela **Conta**, em "Sou o administrador", digite o mesmo valor. O quadro some depois disso, e
   **Mais → Administrador** aparece só para você.

Nunca escreva o código no repositório, que é público. Com menos de 16 caracteres ele é ignorado.

## Senha esquecida

O administrador abre a pessoa no painel e toca **Gerar código de nova senha** (vale 24 horas). Ela usa
o código em **Conta → Esqueci a senha**. O administrador usa ali o próprio `CODIGO_ADMIN`.

## Como funciona

| Arquivo | Papel |
|---|---|
| `src/megasena/web/contas/nucleo.js` | rotas `/contas/*`: cadastro, sessão, jogos e administrador |
| `src/megasena/web/contas/banco.js` | o banco: um Durable Object com SQLite, criado pelo deploy |
| `src/megasena/web/pwa/conta.js` | entrar, sair e sincronizar |
| `src/megasena/web/pwa/dados-conta.js` | valida os jogos e junta as cópias de dois aparelhos |
| `src/megasena/web/pwa/telas/conta.js`, `telas/admin.js` | as telas |

- A senha é esticada no aparelho (PBKDF2, 600 mil voltas) e o servidor guarda só um resumo com sal.
- A sessão é um cookie `HttpOnly`, `Secure` e `SameSite=Strict`, de 60 dias. O banco guarda só o resumo dele.
- Tentativas de senha têm limite por usuário e por IP; o IP some em até 1 hora.
- O aparelho grava primeiro nele mesmo e sincroniza depois, então o app segue funcionando sem internet.
  Se dois aparelhos mudarem ao mesmo tempo, as mudanças são juntadas.
- Prévias de PR usam um banco separado.
- Se o texto do aviso mudar, aumente `TERMO` em `nucleo.js` e em `telas/conta.js`.

Testar no PC: `python run.py pwa construir`, crie `.dev.vars` com `CODIGO_ADMIN=...` (já no
`.gitignore`) e rode `npx wrangler dev`.
