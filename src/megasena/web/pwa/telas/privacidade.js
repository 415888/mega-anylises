// Privacidade e avisos: o que o app guarda, onde, e o que ele não é.
export const titulo = 'Privacidade e avisos';

export async function render(main) {
  main.innerHTML = `
    <section class="card"><h2 class="h2">Seus dados ficam no aparelho</h2>
      <p class="sub">O app não tem conta, anúncios, cookies nem ferramenta de rastreio. Caderno, Salvos e a cartela marcada
        ficam gravados só neste navegador, e os cálculos rodam aqui. Quem publica o app não recebe esses dados.</p>
      <p class="sub">O site é hospedado na Cloudflare, que recebe os dados técnicos de qualquer acesso, como endereço IP e tipo de navegador,
        para entregar as páginas e proteger o serviço.</p>
      <p class="sub">Para trazer os resultados novos, o app consulta a Caixa e, se ela não responder, o projeto público
        <a href="https://github.com/guto-alves/loterias-api" rel="noopener" target="_blank">guto-alves/loterias-api</a>.
        Eles recebem o seu endereço IP e o número do concurso pedido, nunca os seus jogos.</p>
      <p class="sub">O link de um bolão leva os jogos e as cotas no próprio endereço, depois do “#”. Essa parte não é enviada ao
        servidor, mas quem recebe o link vê os jogos. Nomes não entram.</p>
      <p class="sub">Se você usar o app por um assistente de IA (Claude, ChatGPT ou Gemini), as dezenas que você disser passam pelo assistente
        e pelo nosso servidor, que calcula a resposta e não guarda os jogos. O Caderno e os Salvos continuam só no aparelho: o assistente não os vê.</p></section>
    <section class="card"><h2 class="h2">Como apagar ou guardar</h2>
      <p class="sub">Para apagar tudo, limpe os dados deste site no navegador ou desinstale o app. Não há cópia em outro lugar:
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
