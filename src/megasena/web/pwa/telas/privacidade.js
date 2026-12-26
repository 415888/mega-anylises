// Privacidade e avisos: o que o app guarda, onde, e o que ele não é.
export const titulo = 'Privacidade e avisos';

export async function render(main) {
  main.innerHTML = `
    <section class="card"><h2 class="h2">O administrador vê os jogos que você salva</h2>
      <p class="sub">O app não tem login, anúncios nem ferramenta de rastreio. Caderno, Salvos e a cartela marcada ficam neste navegador, e os
        cálculos rodam no aparelho. Uma cópia do Caderno e dos Salvos vai para o banco do app, na Cloudflare.</p>
      <p class="sub"><b>O que vai:</b> dezenas, coleções (com o nome que você deu), concurso, mês, valores e prêmios, um código sorteado para este aparelho, as datas do
        primeiro e do último envio e a hora em que cada jogo chegou. <b>O que não vai:</b> seu nome e as anotações do Caderno.</p>
      <p class="sub"><b>Quem vê:</b> só o administrador do app, uma pessoa, que compara os jogos de todos, vê quem acertou mais em cada
        concurso e pode dar um apelido ao seu aparelho. O apelido fica no banco e some se você apagar os jogos de lá. Nenhum outro usuário vê os seus jogos pelo app.</p>
      <p class="sub">Uma vez por dia, o servidor soma os jogos de todos e separa as dezenas em pouco, médio e muito escolhidas. Isso só é usado
        com 20 aparelhos ou mais, nas sugestões em <a href="#/salvos">Salvos</a>. O seu gosto pessoal é calculado no seu aparelho.</p>
      <p class="sub"><b>Para não enviar:</b> em <a href="#/dados">Dados &amp; motores</a>, toque em “Parar de enviar e apagar do banco”.
        O app continua funcionando igual. Para barrar abusos, o servidor guarda o endereço IP de quem envia por até 2 horas.</p></section>
    <section class="card"><h2 class="h2">Outros acessos</h2>
      <p class="sub">O site é hospedado na Cloudflare, que recebe os dados técnicos de qualquer acesso, como endereço IP e tipo de navegador,
        para entregar as páginas e proteger o serviço.</p>
      <p class="sub">Para trazer os resultados novos, o app consulta a Caixa e, se ela não responder, o projeto público
        <a href="https://github.com/guto-alves/loterias-api" rel="noopener" target="_blank">guto-alves/loterias-api</a>.
        Eles recebem o seu endereço IP e o número do concurso pedido, nunca os seus jogos.</p>
      <p class="sub">O link de um bolão leva os jogos e as cotas no próprio endereço, depois do “#”. Essa parte não é enviada ao
        servidor, mas quem recebe o link vê os jogos. Nomes não entram.</p>
      <p class="sub">Se você usar o app por um assistente de IA (Claude, ChatGPT ou Gemini), as dezenas que você disser passam pelo assistente
        e pelo nosso servidor, que calcula a resposta e não guarda os jogos. O assistente não vê o seu Caderno nem os seus Salvos.</p></section>
    <section class="card"><h2 class="h2">Como apagar ou guardar</h2>
      <p class="sub">Primeiro pare o envio em <a href="#/dados">Dados &amp; motores</a>, para apagar a cópia do banco. Depois limpe os dados deste site no
        navegador ou desinstale o app. Cópias de segurança da Cloudflare somem em até 30 dias. O banco do app não devolve os jogos ao aparelho:
        exporte um backup em <a href="#/caderno">Caderno</a> ou <a href="#/salvos">Salvos</a> antes.</p></section>
    <section class="card"><h2 class="h2">O que este app não é</h2>
      <p class="sub">É um projeto independente, de estudo de estatística, sem vínculo com a Caixa. Não vende nem registra apostas.
        Só o resultado publicado pela Caixa tem valor oficial.</p>
      <p class="sub">Nenhuma análise prevê o próximo sorteio nem aumenta a chance de ganhar: 1 em 50.063.860 por aposta simples.</p></section>
    <section class="card"><h2 class="h2">18+ · Jogue com responsabilidade</h2>
      <p class="sub">Loteria é proibida para menores de 18 anos. Aposte só o que pode perder. Se o jogo estiver fazendo mal a você ou à sua família,
        procure apoio, por exemplo uma unidade de saúde do SUS.</p></section>
    <section class="card"><h2 class="h2">Contato</h2>
      <p class="sub">Dúvidas e problemas: <a href="https://github.com/415888/mega-anylises/issues" rel="noopener" target="_blank">página do projeto no GitHub</a>.</p></section>`;
}
