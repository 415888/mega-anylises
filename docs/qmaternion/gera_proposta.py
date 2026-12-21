from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import sys
F='/usr/share/fonts/truetype/dejavu/'
pdfmetrics.registerFont(TTFont('S',F+'DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('SB',F+'DejaVuSans-Bold.ttf'))
pdfmetrics.registerFont(TTFont('M',F+'DejaVuSansMono.ttf'))
from reportlab.lib.fonts import addMapping
addMapping('S',0,0,'S');addMapping('S',1,0,'SB');addMapping('S',0,1,'S');addMapping('S',1,1,'SB')
AC=colors.HexColor('#0F6E56'); AM=colors.HexColor('#B7791F'); GR=colors.HexColor('#555555'); LT=colors.HexColor('#EEF5F2')
b=ParagraphStyle('b',fontName='S',fontSize=9.5,leading=13.5,spaceAfter=5)
sm=ParagraphStyle('sm',parent=b,fontSize=8.3,leading=11,spaceAfter=0)
h1=ParagraphStyle('h1',fontName='SB',fontSize=19,leading=24,textColor=AC,spaceAfter=4)
h2=ParagraphStyle('h2',fontName='SB',fontSize=13,leading=17,textColor=AC,spaceBefore=10,spaceAfter=5)
h3=ParagraphStyle('h3',fontName='SB',fontSize=10.5,leading=14,textColor=colors.black,spaceBefore=6,spaceAfter=3)
sub=ParagraphStyle('sub',parent=b,textColor=GR,fontSize=9)
eq=ParagraphStyle('eq',fontName='M',fontSize=10,leading=14,alignment=1,spaceBefore=3,spaceAfter=7,textColor=AC)
bul=ParagraphStyle('bul',parent=b,leftIndent=12,bulletIndent=2,spaceAfter=2.5)
def P(t,s=b): return Paragraph(t,s)
def B(items): return [Paragraph(i,bul,bulletText='•') for i in items]
def T(data,widths,head=True,zebra=True):
    rows=[[Paragraph(str(c),sm) for c in r] for r in data]
    t=Table(rows,colWidths=widths,repeatRows=1 if head else 0)
    st=[('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#BBBBBB')),
        ('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]
    if head: st+= [('BACKGROUND',(0,0),(-1,0),LT)]
    t.setStyle(TableStyle(st)); return t
W=17*cm
s=[]
s+=[P('Qmaternion: da máquina de adivinhar ao aprendizado de máquina',h1),
    P('Proposta de features e roadmap para o app Mega-Sena · 21/12/2026',sub),
    P('Base: estudo Qmaternion (projeto antigo), PR 22 da Etapa 5 de inferência e os vídeos "Computação Analógica" e "Explicando o Aprendizado de Máquina" do Prof. Aguinaldo Prandini Ricieri (Museu da Matemática Prandiano).',sub),Spacer(1,6)]

s+=[P('1. Onde estamos',h2)]
s+=[T([['Peça','Situação hoje'],
 ['Equação Qmaternion','<b>Q = 32X1 + 1X2 + 16X3 + 2X4 + 8X5 + 4X6</b> (b0 = 0). Reconstrói qualquer dezena de 1 a 60 sem erro. O coeficiente de cada cartão é o menor número dele.'],
 ['Cartões X1–X6','Índice bitmap: cada cartão lista as dezenas com aquele bit igual a 1. Arquivos PDF/XLSX em projeto-antigo/.'],
 ['Adivinhador','Existe só no CLI: <font face="M">python run.py inferencia qmaternion --adivinhar 1 2 5</font> → 41.'],
 ['Testes contra o acaso','Etapa 5 (PR 22): contagem por cartão e paridade de Walsh. Os 12 testes ficaram dentro do acaso (p entre 0,12 e 0,97).'],
 ['Estatística','Distribuição de quantos cartões cada dezena ativa: 6 dezenas em 1, 15 em 2, 20 em 3, 15 em 4 e 4 em 5 (31, 47, 55, 59). Nenhuma está nos 6, porque 63 > 60.'],
],[3.6*cm,W-3.6*cm])]

s+=[P('2. O que os dois vídeos acrescentam',h2)]
s+=[P('Vídeo 1: "Computação Analógica" (4 min)',h3)]
s+=B(['Seis <b>placas coloridas</b>, cada uma com números de 1 a 63 fora de ordem e alguns furos.',
 'Para cada placa, a pergunta é "seu número está aqui?". A placa entra na caixa <b>"Hekságonos"</b> quando a resposta é sim.',
 'A caixa tem <b>6 visores em hexágono</b> em volta de um "2^x". Cada placa mostra o próprio peso num visor e é furada nos outros. No exemplo apareceram 1, 4, 16 e 2, que somam <b>23</b>. Os visores dos pesos 8 e 32 ficaram vazios porque essas placas não entraram.'])
s+=[P('Vídeo 2: "Explicando o Aprendizado de Máquina" (24 min)',h3)]
s+=B(['<b>Parte 1:</b> Q = 8X1 + 1X2 + 4X3 + 2X4 com os números de 1 a 15. A tabela vazia é a "Deixis in Phantasma" e, depois de preenchida com 0 e 1, vira a "Deixis ad Oculus". Depois ela é passada para 4 cartões perfurados. Por exemplo, o 13 está em X1, X2 e X3, então 8 + 1 + 4 = 13.',
 '<b>Parte 2 (o "app"):</b> as colunas viram sintomas sim/não (febre, diarreia, manchas, tosse) e o modelo é y = b0 + b1X1 + … + b4X4, em que y &gt; 0 é saudável e y &lt; 0 é doente.',
 'Os pesos b nascem de um <b>gerador aleatório</b> (o "cromossomo" de um <b>algoritmo genético</b>). O primeiro cromossomo acerta 4 de 5 pacientes (80%). O algoritmo muta os pesos e repete até convergir para 100%.',
 '<b>Extensão:</b> faixas de y separam várias classes (doença A, B, C, D).'])
s+=[P('<b>Ponte com o nosso projeto:</b> nos cartões os pesos são conhecidos (2^k) e a máquina acerta sempre, porque existe uma regra. No classificador os pesos são aprendidos dos dados. A Mega-Sena é aleatória, então qualquer peso aprendido precisa ser validado contra o acaso, como manda a regra do projeto.',b)]

s+=[P('3. Ideias e alternativas',h2)]
s+=[P('A. Máquina de adivinhar visual (o "Hekságonos" digital)',h3)]
s+=[P('O usuário pensa numa dezena e vê as placas uma a uma, respondendo sim ou não. As placas aceitas "entram" na caixa, os visores acendem e a soma revela o número. Depois da revelação, o app mostra a linha da tabela Deixis ad Oculus e os bits.',b)]
s+=[T([['Alternativa','Placas / lados','Faixa','Para que serve'],
 ['A1. Hexágono','6','1 a 63 (usamos 1 a 60)','Fiel ao vídeo e ao Qmaternion. É a base.'],
 ['A2. Heptágono com paridade','6 + 1','1 a 60','A 7ª placa é um bit de paridade. Se a pessoa errar uma resposta, a máquina percebe, mas não sabe qual foi.'],
 ['A3. Decágono de Hamming','6 + 4 = 10','1 a 60','Código de Hamming: 4 placas de conferência corrigem <b>uma resposta errada</b> (ou uma mentira) e ainda acertam o número. É a resposta à ideia de um polígono com mais lados.'],
 ['A4. Octógono','8','1 a 255','Mostra o crescimento 2^n: um lado a mais dobra a faixa. Serve para outras loterias ou para números maiores.'],
 ['A5. Quadrado (vídeo 2)','4','1 a 15','Modo didático, com os pesos 8, 1, 4, 2 da lousa, para comparar com o modelo completo.'],
],[3.6*cm,2.3*cm,3.1*cm,W-9*cm])]
s+=[Spacer(1,4),P('<b>Ordem dos visores no polígono:</b> podemos pôr os pesos em ordem crescente (1, 2, 4, 8, 16, 32) ou na ordem do Qmaternion (32, 1, 16, 2, 8, 4).',b)]

s+=[P('B. Placas imprimíveis (computação analógica de verdade)',h3)]
s+=B(['Um PDF para imprimir e recortar: 6 placas com as dezenas do cartão <b>embaralhadas</b> (para esconder a regra), com cor própria e marcação do visor e dos furos.',
 'Alternativas: numa grade 6×5 (30 casas, já que cada cartão tem 28 a 30 dezenas) ou numa grade 7×7 com furos, como a do vídeo. Opcionalmente, a caixa hexagonal como molde para cortar em papelão.',
 'Variante em cartões soltos, sem a caixa: a soma se faz pelo menor número de cada cartão escolhido, que é o próprio peso.'])

s+=[P('C. O algoritmo genético redescobre os pesos (ML quando existe uma regra)',h3)]
s+=[P('Damos ao algoritmo só a tabela de bits (X1 a X6) e as dezenas de 1 a 60, sem os pesos. Ele precisa descobrir sozinho 32, 1, 16, 2, 8, 4. É o vídeo 2 aplicado ao nosso Qmaternion.',b)]
s+=B(['<b>C1. Algoritmo genético</b> como no vídeo: uma população de cromossomos (b0…b6), avaliada pelo erro em cada dezena, com seleção, cruzamento e mutação. O gráfico mostra a convergência geração a geração.',
 '<b>C2. Mínimos quadrados</b>, a solução exata em um passo, para comparar com o algoritmo genético.',
 '<b>C3. Perceptron</b>, a versão do classificador com sinal y &gt; 0 / y &lt; 0, como o exemplo dos pacientes.',
 '<b>C4. Pesos embaralhados</b>: começar da lousa (8, 1, 4, 2) e ver o algoritmo corrigir a ordem para a que reconstrói 1 a 60.'])

s+=[P('D. O mesmo aprendizado aplicado à Mega-Sena (ML contra o acaso)',h3)]
s+=[P('Cada dezena em cada concurso vira uma "lição", como os pacientes do vídeo. As características (features) são conhecidas antes do sorteio e o rótulo é se a dezena saiu no concurso seguinte. O algoritmo aprende pesos e escolhe as 6 dezenas de maior y.',b)]
s+=[T([['Features (0/1 ou números)','Validação'],
 ['Os 6 bits dos cartões X1–X6, par, primo, moldura/centro, atraso, frequência nos últimos 100, saiu no último concurso.',
  'Treino nos concursos antigos e teste nos recentes, sem olhar o futuro. Comparação com milhares de carteiras aleatórias (o acaso prevê 0,6 acerto por jogo), teste de permutação e correção de Holm, como na Etapa 4.']],[W/2,W/2])]
s+=[Spacer(1,3),P('O resultado esperado é que ele não supere o acaso. O contraste com a ideia C (100% de acerto quando há regra) é a lição central: <b>o ML só aprende o que existe nos dados</b>.',b)]

s+=[P('E. Teoria da informação: quantas perguntas são necessárias?',h3)]
s+=B(['Uma dezena precisa de log₂ 60 ≈ 5,91 bits, então 6 perguntas sim/não. Com cartões fixos, as perguntas são as mesmas para todo mundo (computação analógica).',
 'Alternativa adaptativa: uma busca binária ("é maior que 30?") também usa 6 perguntas, mas cada pergunta depende da resposta anterior. Vale mostrar as duas lado a lado.',
 'Um jogo inteiro de 6 dezenas precisa de log₂ 50.063.860 ≈ 25,6 bits, ou seja, <b>26 perguntas</b>. Seria o modo "adivinhe o jogo que eu pensei".'])

s+=[P('F. Classes por faixas (extensão multi-classe do vídeo)',h3)]
s+=[P('Usar faixas de y para separar jogos em classes descritivas, por exemplo pelo padrão de ímpares/pares/primos ou pela soma, ligando com a aba Jogar. É só descritivo: não muda a chance de nenhum jogo.',b)]

s+=[P('4. Roadmap proposto',h2)]
s+=[P('Uma fase por vez, cada uma com testes e um PR, como fizemos no roadmap de inferência. As fases 1, 2 e 5 podem trocar de ordem, conforme o que você quiser ver primeiro.',b)]
s+=[T([['Fase','Entrega','Como usar','Pronto quando'],
 ['0. Base','Módulo <font face="M">cartoes.py</font> generalizado: n bits, ordem de pesos configurável, faixa máxima, códigos de paridade e Hamming.','<font face="M">qmaternion --cartoes --bits 6 --ordem 32,1,16,2,8,4</font>','Testes confirmam reconstrução sem erro para 4, 6 e 8 bits e em todas as ordens.'],
 ['1. Máquina visual','Nova aba "Máquina" (ou dentro de Análise): polígono em SVG, placas uma a uma, visores acendendo, revelação e linha Deixis ad Oculus. Modos A1, A4 e A5.','App web','Adivinha corretamente as 60 dezenas num teste automático do fluxo.'],
 ['2. Placas para imprimir','PDF com as 6 placas embaralhadas e coloridas e o molde da caixa.','<font face="M">qmaternion --placas-pdf</font>','O PDF abre e cada placa tem exatamente as dezenas do cartão.'],
 ['3. Algoritmo genético × pesos','Algoritmo genético, mínimos quadrados e perceptron redescobrindo 32, 1, 16, 2, 8, 4. Gráfico de convergência. Script em R equivalente.','<font face="M">ml pesos --metodo ga</font>','Converge para 100% de acerto. Python e R concordam.'],
 ['4. ML na Mega-Sena','Classificador por dezena com treino/teste temporal, comparado com carteiras aleatórias, permutação e Holm. Painel "ML contra o acaso".','<font face="M">ml megasena</font>','Relatório com p-valores. Calibração: com dados simulados honestos, rejeita cerca de 5%.'],
 ['5. Correção de erro','Modos A2 (paridade) e A3 (Hamming, 10 placas). A máquina aponta a resposta errada e mesmo assim acerta.','App web e CLI','Teste com uma resposta trocada em cada posição: 100% corrigido no modo Hamming.'],
 ['6. Informação','Modo adaptativo (busca binária) e "adivinhe o jogo inteiro" com 26 perguntas.','App web','Acerta os 6 números com até 26 perguntas.'],
],[2.6*cm,6.4*cm,3.8*cm,W-12.8*cm])]

s+=[KeepTogether([P('5. Para decidirmos juntos',h2)]+B(['<b>Por onde começar?</b> Minha sugestão é a Fase 0 e depois a 3 e a 4 (a lição do ML), com a máquina visual (Fase 1) logo em seguida. Se preferir algo para mostrar primeiro, a Fase 1 pode vir antes.',
 '<b>Qual polígono vira padrão na máquina?</b> Hexágono (fiel ao vídeo) com o decágono de Hamming como modo avançado, ou outro?',
 '<b>Ordem dos visores:</b> crescente ou a ordem Qmaternion (32, 1, 16, 2, 8, 4)?',
 '<b>Placas:</b> grade 6×5 simples ou 7×7 com furos, como a do vídeo?',
 '<b>Features da Fase 4:</b> quais características você quer testar além das listadas?']))]
s+=[Spacer(1,6),P('Lembrete do projeto: a Mega-Sena é aleatória e nenhum modelo prevê sorteios. As fases de ML servem para aprender a técnica e para validar contra o acaso, não para prometer acertos.',sub)]
def foot(c,d):
    c.saveState();c.setFont('S',7.5);c.setFillColor(GR);c.drawString(2*cm,1.2*cm,'Projeto Mega-Sena · Proposta Qmaternion + ML');c.drawRightString(19*cm,1.2*cm,'p. %d'%d.page);c.restoreState()
doc=SimpleDocTemplate(sys.argv[1],pagesize=A4,leftMargin=2*cm,rightMargin=2*cm,topMargin=1.8*cm,bottomMargin=1.8*cm,title='Proposta Qmaternion + ML',author='Projeto Mega-Sena')
doc.build(s,onFirstPage=foot,onLaterPages=foot)
