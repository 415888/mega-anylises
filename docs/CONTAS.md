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
   Secrets → Add**. Tipo **Secret**, nome `CODIGO_ADMIN`, valor sorteado por um gerenciador
   de senhas, com 24 caracteres ou mais. Guarde-o nele: esse valor também recupera a senha e o autenticador.
2. No app: **Mais → Entrar → Criar conta**.
3. Na tela **Conta**, em "Sou o administrador", digite o mesmo valor. O quadro some depois disso, e
   **Mais → Administrador** aparece só para você.
4. Abra o painel, digite o `CODIGO_ADMIN` mais uma vez e adicione a chave a um aplicativo autenticador
   (Google Authenticator, Microsoft Authenticator). A partir daí o painel pede o código de 6 dígitos.
5. Ligue a verificação em duas etapas também na Cloudflare e no GitHub: quem entra neles controla o app.

Nunca escreva o código no repositório, que é público. Com menos de 24 caracteres ele é ignorado.

## Senha esquecida

O administrador abre a pessoa no painel e toca **Gerar código de nova senha** (vale 24 horas). Ela usa
o código em **Conta → Esqueci a senha**. O administrador usa ali o próprio `CODIGO_ADMIN`.

## Sugestões que aprendem

Em **Salvos → Sugestão no seu gosto**, o app sorteia jogos com mais peso para as dezenas que a própria
pessoa costuma escolher (conta feita no aparelho) e prefere as dezenas que menos gente escolhe. A chance
de ganhar é a mesma de qualquer jogo. O que muda é a tendência de dividir o prêmio com menos gente.

A popularidade sai uma vez por dia, em três faixas (pouco, médio e muito escolhida), com ruído estatístico
e só com 20 contas ou mais com jogos. Um usuário não consegue deduzir dela o jogo de outro. Jogos
sugeridos pelo app não entram no aprendizado.

## Combinações por score

No painel, **Escolher combinações por score** lista jogos aprovados pelas regras com o score da análise (o
mesmo de Jogar e de Buscar) acima de um mínimo, 9 no início. Os marcados vão para a coleção **Score** dos Salvos do administrador e
não entram no aprendizado das sugestões. O score organiza a escolha; não aumenta a chance de ganhar, e a
tela mostra a comparação com os sorteios reais até 2024 (as tabelas do score usam dados de 2025 em diante).

O botão só aparece com o painel aberto, mas a conta (`/api/score`) usa apenas sorteios públicos e o código
do repositório: não é segredo.

## Proteção do administrador

- Três coisas: a senha, a posse do `CODIGO_ADMIN` (para virar administrador) e o código do autenticador,
  que muda a cada 30 segundos e só vale uma vez.
- O painel fecha sozinho em 30 minutos. Cada abertura pede um código novo.
- O segredo do autenticador fica cifrado (AES-256-GCM) com uma chave tirada do `CODIGO_ADMIN`, que não
  está no banco. Se o `CODIGO_ADMIN` mudar, ligue o autenticador de novo.
- Tentativas erradas são bloqueadas por 15 minutos, venham de pessoas ou de programas.
- A segurança não depende de esconder o código: quem lê o repositório continua sem a senha, o
  `CODIGO_ADMIN` e o autenticador. As telas de qualquer site chegam ao navegador e sempre podem ser lidas.

## Como funciona

| Arquivo | Papel |
|---|---|
| `src/megasena/web/contas/nucleo.js` | rotas `/contas/*`: cadastro, sessão, jogos e administrador |
| `src/megasena/web/contas/totp.js` | código do autenticador e a cifra do segredo |
| `src/megasena/web/contas/banco.js` | o banco: um Durable Object com SQLite, criado pelo deploy |
| `src/megasena/web/pwa/conta.js` | entrar, sair e sincronizar |
| `src/megasena/web/pwa/dados-conta.js` | valida os jogos e junta as cópias de dois aparelhos |
| `src/megasena/web/pwa/gosto.js` | sugestões a partir do gosto da pessoa e dos totais |
| `src/megasena/web/pwa/telas/conta.js`, `telas/admin.js`, `telas/admin-score.js` | as telas |

- A senha é esticada no aparelho (PBKDF2, 600 mil voltas) e o servidor guarda só um resumo com sal.
- A sessão é um cookie `HttpOnly`, `Secure` e `SameSite=Strict`, de 60 dias. O banco guarda só o resumo dele.
- Tentativas de senha têm limite por usuário e por IP; o IP some em até 2 horas.
- O aparelho grava primeiro nele mesmo e sincroniza depois, então o app segue funcionando sem internet.
  Se dois aparelhos mudarem ao mesmo tempo, as mudanças são juntadas.
- Prévias de PR usam um banco separado.
- Se o texto do aviso mudar, aumente `TERMO` em `nucleo.js` e em `telas/conta.js`.

Testar no PC: `python run.py pwa construir`, crie `.dev.vars` com `CODIGO_ADMIN=...` (já no
`.gitignore`) e rode `npx wrangler dev`.
