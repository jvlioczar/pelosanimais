"""Gera o site a partir de data/catalogo.xml e data/capitulos/*.xml (exportados do doc original). Uso: python tools/build.py"""
import collections, glob, html, json, os, re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alem
import md2xml
import biblioteca
import politicas
import debate
from ruins import RUINS, TIPOS
from conexoes import DEPOIS, MOTIVOS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Versão em inglês: `python tools/build.py en` gera o site em ../fortheanimals (fortheanimals.biblioverse.org).
# Os textos traduzidos ficam em tools/en/; o que ainda não foi traduzido aparece no relatório do fim do build.
import en
EN = 'en' in sys.argv[1:]
OUT = os.path.join(os.path.dirname(ROOT), 'fortheanimals') if EN else ROOT
SITE_PT, SITE_EN = 'https://pelosanimais.biblioverse.org', 'https://fortheanimals.biblioverse.org'
SITE = SITE_EN if EN else SITE_PT
# Cloudflare Web Analytics: um site (token) por hostname; troque aqui se mudar.
CF_TOKEN_PT, CF_TOKEN_EN = '7f91cde327dd4e8c9c75942a2b8dd2a3', '9ba962e23212402faf716f9bf64b05ca'
CF_TOKEN = CF_TOKEN_EN if EN else CF_TOKEN_PT
CF_BEACON = "<!-- Cloudflare Web Analytics --><script defer src='https://static.cloudflareinsights.com/beacon.min.js' data-cf-beacon='{\"token\": \"" + CF_TOKEN + "\"}'></script><!-- End Cloudflare Web Analytics -->"
EN_NO_AR = True  # vira True quando fortheanimals.biblioverse.org estiver publicado: só então o site em português mostra o botão EN e o hreflang
BILINGUE = EN or EN_NO_AR
NOME = en.NOME if EN else 'Guia de Argumentação Pelos Animais'
CURTO = en.CURTO if EN else 'Guia de Argumentação'
def _ultima_mudanca():
    """Data da última alteração no conteúdo (capítulos, catálogo, ferramentas, estilo), para o sitemap."""
    import datetime, glob as _g
    r = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    arqs = _g.glob(os.path.join(r, 'data', '**', '*.*'), recursive=True) + _g.glob(os.path.join(r, 'tools', '*.py')) + [os.path.join(r, 'assets', n) for n in ('style.css', 'app.js')]
    return datetime.date.fromtimestamp(max(os.path.getmtime(a) for a in arqs if os.path.exists(a))).isoformat()
ATUALIZADO = _ultima_mudanca()
# lastmod por conteúdo: data/lastmod.json guarda, por idioma e por página, o hash do <main> renderizado e a data em que ele mudou.
# A data só avança quando o hash muda; edições em ferramentas, estilo ou mtime de arquivos não mexem nela.
LASTMOD_JSON = os.path.join(ROOT, 'data', 'lastmod.json')
try: _LM = json.load(open(LASTMOD_JSON, encoding='utf-8'))
except FileNotFoundError: _LM = {}
_LM_LG = _LM.setdefault('en' if EN else 'pt', {})
_LM_NOVO = {}
LASTMOD, ALTERNA = {}, {}
def _publicacoes():
    """Data em que cada página de argumento, falácia, viés, objeção política, "ruim" ou tema de "além" foi publicada pela primeira vez: o primeiro commit que criou o arquivo
    no repositório do site (pelosanimais ou fortheanimals). Página ainda não publicada usa a data de hoje."""
    import subprocess
    pastas = ('arguments', 'fallacies', 'biases', 'political', 'stop-saying', 'beyond') if EN else ('argumentos', 'falacias', 'vieses', 'politicas', 'ruins', 'alem')
    try:
        saida = subprocess.run(['git', '-C', OUT, 'log', '--diff-filter=A', '--name-only', '--format=@%ad', '--date=short', '--', *pastas],
                               capture_output=True, text=True, encoding='utf-8', timeout=60).stdout
    except Exception:
        return {}
    pub, data = {}, None
    for ln in saida.splitlines():
        if ln.startswith('@'): data = ln[1:]
        elif ln.strip() and data: pub[ln.strip()] = data  # o log vem do mais novo ao mais antigo: fica a data mais antiga
    return pub
PUBLICADO = _publicacoes()
HOJE = __import__('datetime').date.today().isoformat()
EXT = 'target="_blank" rel="noopener"'
PT_ONLY = set()  # páginas ainda sem versão em inglês: sem botão EN, sem hreflang e fora do site em inglês (nenhuma por enquanto)
IND_AVISO = ('Este é um argumento indireto: discute saúde, ambiente, economia, praticidade ou quem defende o veganismo, e não se os animais merecem respeito. '
    'Muitos ativistas contestam o uso desse tipo de argumento na defesa dos animais, porque ele escapa do que importa. '
    'Outros movimentos sociais não fazem isso: ninguém defende os direitos de pessoas discriminadas dizendo que tratá-las com justiça faz bem ao meio ambiente. '
    'Aqui, os fatos servem para corrigir o que está errado; a justificativa moral vem do respeito aos animais.')
import hashlib as _h
VER_CSS = _h.md5(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'style.css'), 'rb').read()).hexdigest()[:8]
VER_DEB = _h.md5(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'debate.js'), 'rb').read()).hexdigest()[:8]
VER_JS = _h.md5(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'app.js'), 'rb').read()).hexdigest()[:8]
VER_TR = _h.md5(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'trecho.js'), 'rb').read()).hexdigest()[:8]
if EN:  # no site em inglês os scripts passam pela tradução; a versão muda também quando ela muda, para o navegador baixar o arquivo novo
    _trad = b''.join(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'en', n), 'rb').read() for n in ('ui.py', '__init__.py'))
    VER_JS = _h.md5(bytes.fromhex(VER_JS) + _trad).hexdigest()[:8]
    VER_DEB = _h.md5(bytes.fromhex(VER_DEB) + _trad).hexdigest()[:8]
    VER_TR = _h.md5(bytes.fromhex(VER_TR) + _trad).hexdigest()[:8]
IND_TEMA = {'G': 'saúde e nutrição', 'H': 'ambiente e agricultura', 'I': 'a utilidade de testes, roupas, lazer, trabalho e companhia',
    'J': 'custo, praticidade e economia', 'K': 'eficácia e responsabilidade individual', 'L': 'quem defende o veganismo', 'M': 'a experiência de quem tentou ser vegano e desistiu'}
IND_EXEMPLO = {
    'G': 'Se o veganismo fosse defendido pela saúde, quem consegue ser saudável comendo animais, e muita gente consegue, não teria razão para mudar. E, se surgisse um produto animal comprovadamente mais saudável, o mesmo argumento passaria a defender a exploração. A saúde de quem come não diz se é justo o que se faz ao animal.',
    'H': 'Se o veganismo fosse defendido pelo ambiente, uma exploração de baixo impacto seria aceitável, mesmo que matasse mais seres sencientes. E ela já é promovida: criação de insetos, caça "sustentável", couro "sustentável". É possível reduzir o impacto ambiental e aumentar a exploração ao mesmo tempo.',
    'I': 'Se a defesa dos animais dependesse de mostrar que testes, roupas ou diversão com animais são inúteis, bastaria um uso útil para justificá-los. Mas a utilidade não decide a questão: nenhum benefício justifica usar pessoas que não consentiram, e o mesmo vale para os animais.',
    'J': 'Se o veganismo fosse defendido por ser barato, prático ou bom para a economia, bastaria uma situação em que a exploração fosse mais barata ou gerasse mais empregos para justificá-la. Ninguém aceita esse raciocínio quando as vítimas são humanas: explorar pessoas também já foi lucrativo.',
    'K': 'Se o veganismo fosse defendido só pelo impacto de cada pessoa, quem provasse que sua compra não muda nada estaria liberado. Mas ninguém aceita isso para outros danos: participar de uma injustiça continua errado mesmo quando a parte de cada um é pequena.',
    'M': 'Se o veganismo dependesse de ser fácil para todos, bastaria alguém ter dificuldade para que ele deixasse de valer. Mas a dificuldade de uma pessoa, que merece ser ouvida e ajudada, não muda o que acontece com os animais: ela pede apoio prático, e não uma nova conclusão moral.',
    'L': 'Se a questão dependesse de quem defende os animais, bastaria os veganos serem simpáticos e coerentes para o argumento valer, ou chatos e incoerentes para deixar de valer. Mas os animais sofrem do mesmo jeito, seja quem for o mensageiro.',
}
def aviso_ind(fc, rot, pre='../'):
    """Aviso no alto de cada capítulo e de cada família da Parte IND. O exemplo muda com a família (IND_EXEMPLO)."""
    fund = f'{pre}alem/fundamentos.html'
    return (f'<aside class="aviso-ind"><details><summary><span>{rot}</span>'
        + L('<b>A resposta a este argumento é indireta.</b> <i>Toque para ver por que ela não basta, e como usá-la melhor.</i>',
            '<b>The answer to this argument is indirect.</b> <i>Tap to see why it isn\'t enough, and how to use it better.</i>')
        + '</summary>'
        + L(f'<p><strong>Este é um argumento indireto, e a resposta a ele também é indireta.</strong> Ele discute {IND_TEMA[fc]}, e não se os animais merecem respeito. '
            f'A questão de fundo da defesa dos animais corre em paralelo a esta: é a senciência, a capacidade que os animais têm de ser prejudicados e beneficiados (<a href="{fund}">veja o que sustenta a ética animal</a>).</p>'
            '<p>Muitos ativistas contestam o uso desse tipo de argumento na defesa dos animais, porque ele escapa do que importa. Outros movimentos não se defendem assim: '
            'ninguém sustenta o antirracismo dizendo que ele faz bem ao meio ambiente, à saúde dos brancos ou à economia. O dano causado às vítimas já é a razão.</p>',
            f'<p><strong>This is an indirect argument, and the answer to it is indirect too.</strong> It is about {IND_TEMA[fc]}, not about whether animals deserve respect. '
            f'The underlying question in the defense of animals runs in parallel to this one: it is sentience, the capacity animals have to be harmed and benefited (<a href="{fund}">see what supports animal ethics</a>).</p>'
            '<p>Many activists question using this kind of argument to defend animals, because it sidesteps what matters. Other movements are not defended this way: '
            'no one makes the case for anti-racism by saying it is good for the environment, for the health of white people or for the economy. The harm done to the victims is already the reason.</p>')
        + f'<p><strong>Por que não é bom usá-lo, ou por que sempre complementá-lo com um argumento ético:</strong> {IND_EXEMPLO[fc]}</p>'
        + L('<p>Argumentos indiretos também não levam, sozinhos, ao veganismo. Muitas vezes sustentam, no máximo, o vegetarianismo, a redução do consumo ou o ambientalismo, '
            'que aceitam os usos de animais considerados saudáveis, baratos ou de baixo impacto.</p>'
            '<p>Por isso, discuta os fatos como fatos: corrija o que estiver errado e reconheça o que for verdade. Mas não trate a resposta como fundamento moral, '
            'porque do que <em>é</em> não se chega, sozinho, ao que <em>deve ser</em>: mesmo um benefício real não mostraria que é justo fazer alguém sofrer e morrer para obtê-lo. '
            'Para responder de verdade, mostre que o debate moral é outro: o especismo e o que acontece com os animais como indivíduos. ',
            '<p>Indirect arguments also do not lead to veganism on their own. Often they support, at most, vegetarianism, eating less or environmentalism, '
            'which accept the uses of animals seen as healthy, cheap or low-impact.</p>'
            '<p>So discuss the facts as facts: correct what is wrong and acknowledge what is true. But do not treat the answer as a moral foundation, '
            'because what <em>is</em> does not, on its own, get you to what <em>ought to be</em>: even a real benefit would not show it is just to make someone suffer and die to obtain it. '
            'To really answer, show that the moral debate is a different one: speciesism and what happens to animals as individuals. ')
        + f'<a href="{pre}comece-aqui.html#indiretos">Entenda por quê</a></p></details></aside>')
IND_TEXTO = ('<p>Os argumentos <strong>indiretos</strong> não discutem se é certo explorar os animais. Discutem saúde, ambiente, economia, praticidade ou a credibilidade de quem defende o veganismo. '
    'Muitos ativistas e filósofos dos direitos animais contestam o uso desse tipo de argumento na defesa dos animais, porque ele escapa do que é importante: o respeito aos próprios animais.</p>'
    '<p>Outros movimentos sociais não se apoiam em argumentos indiretos para defender humanos. Ninguém sustenta o antirracismo dizendo que ele faz bem ao meio ambiente, à saúde dos brancos ou à economia, '
    'e quem luta pelos direitos de minorias e de pessoas prejudicadas não precisa provar nada disso: o fato de serem prejudicadas já basta como razão. Mesmo assim, o veganismo é muitas vezes defendido com argumentos de saúde ou de ambiente, '
    'como se o fim da exploração animal não fosse razão suficiente por si.</p>'
    '<p>O argumento indireto corre em paralelo à questão de fundo, que é a senciência: a capacidade dos animais de serem prejudicados e beneficiados (<a href="alem/fundamentos.html">veja o que sustenta a ética animal</a>). '
    'Por isso ele também não leva, sozinho, ao veganismo. Muitas vezes sustenta, no máximo, o vegetarianismo, a redução do consumo ou o ambientalismo, que aceitam os usos de animais considerados saudáveis, baratos ou de baixo impacto.</p>'
    '<p>Os argumentos indiretos são úteis no plano dos fatos: mostram que uma objeção prática é falsa, que a vida vegana é saudável e possível, que a pecuária causa danos. '
    'Mas não justificam, sozinhos, a moralidade de respeitar os animais. E podem até puxar para o lado oposto: couro "sustentável", caça "sustentável", carne orgânica, criação de insetos e '
    'animais geneticamente modificados são defendidos em nome do ambiente e mantêm ou aumentam a exploração (<a href="argumentos/h15.html">H15</a>). '
    'Por isso, cada capítulo da Parte IND responde no terreno do argumento, corrige os fatos e devolve a conversa à pergunta moral.</p>'
    '<p>Quando saúde, proteína ou ambiente são usados para justificar comer animais, o raciocínio costuma falhar em dois planos. No dos fatos, porque as premissas muitas vezes são falsas: '
    'uma alimentação vegetal bem planejada supre as necessidades e causa menos dano ambiental. No moral, porque dá um salto do que <em>é</em> para o que <em>deve ser</em>, '
    'a passagem que os filósofos chamam de <a href="falacias.html#lei-de-hume-do-e-ao-deve">falácia do é-deve</a>: mesmo que comer animais trouxesse algum benefício, isso não mostraria que é justo fazê-los sofrer e morrer para obtê-lo. '
    'Mostrar os fatos é sempre necessário; parar neles, nunca é suficiente. Veja também a diferença entre <a href="comece-aqui.html#respostas">argumentos e respostas diretos e indiretos</a>.</p>')
DESCRICAO = 'Um guia para pessoas que querem conversar melhor e pensar com mais clareza sobre os animais, o veganismo e a ética animal. Ele cataloga de forma sistemática todas as ideias usadas para explorar, causar danos ou matar seres sencientes, ou para evitar ajudá-los, e leva a sério, explicando a fundo os questionamentos e vieses de quem se opõe ao antiespecismo.'
e = lambda s: html.escape(str(s), quote=True)
def L(pt, en):
    """Texto com variáveis nos dois idiomas; os textos fixos são traduzidos por tools/en/ui.py."""
    return en if EN else pt


# Outros projetos citados no Sobre (nome, endereço, descrição) e no JSON-LD dele (relatedLink).
PROJETOS_PT = [('Ética Para Iniciantes', 'https://eticaparainiciantes.biblioverse.org', 'guia de ética em três níveis: teorias, círculo moral, grandes dilemas e filósofos, sempre com fontes.'),
    ('Política Para Iniciantes', 'https://politicaparainiciantes.biblioverse.org', 'guia de política em três níveis, com ferramentas interativas e dossiês dos partidos brasileiros.'),
    ('Ciência Para Iniciantes', 'https://cienciaparainiciantes.biblioverse.org', 'guia de ciência em três níveis: método científico, evidência e como separar ciência de pseudociência.'),
    ('Senciência e Ética', 'https://sentienceandethics.org/pt/', 'site-livro dos 12 volumes de Uma Jornada pela Ética Animal, de Luciano Carlos Cunha, com lições e testes. Também em inglês.'),
    ('Guia de Alimentos Éticos', 'https://ethicalfood.biblioverse.org/pt/', 'diretório e mapa de empresas de proteína alternativa no mundo. Também em inglês.')]
PROJETOS_EN = [('Ethics for Beginners', 'https://eticaparainiciantes.biblioverse.org', 'a three-level guide to ethics: theories, the moral circle, big dilemmas and philosophers, always with sources. In Portuguese.'),
    ('Politics for Beginners', 'https://politicaparainiciantes.biblioverse.org', 'a three-level guide to politics, with interactive tools and dossiers on the Brazilian parties. In Portuguese.'),
    ('Science for Beginners', 'https://cienciaparainiciantes.biblioverse.org', 'a three-level guide to science: the scientific method, evidence and how to tell science from pseudoscience. In Portuguese.'),
    ('Sentience and Ethics', 'https://sentienceandethics.org/', 'the book-site of the 12 volumes of A Journey Through Animal Ethics, by Luciano Carlos Cunha, with lessons and quizzes.'),
    ('Ethical Food Guide', 'https://ethicalfood.biblioverse.org', 'a directory and map of alternative-protein companies around the world.')]

def projetos_html():
    """Seção "Outros projetos" do Sobre (só no site). Nomes e descrições como no hub da BiblioVerse."""
    pt, en = PROJETOS_PT, PROJETOS_EN
    itens = en if EN else pt
    return '<ul>' + ''.join(f'<li><a href="{u}" target="_blank" rel="noopener"><strong>{e(n)}</strong></a>. {e(d[0].upper() + d[1:])}</li>' for n, u, d in itens) + '</ul>'

def autor_html():
    """Tópico "O autor" do Sobre: o mesmo texto do livro (tools/livro_textos.py), em PT ou EN."""
    import livro_textos
    t = livro_textos.SOBRE_AUTOR_EN if EN else livro_textos.SOBRE_AUTOR
    def p(b):
        h = html.escape(b.strip(), quote=False)
        return '<p>' + re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2" target="_blank" rel="noopener">\1</a>', h) + '</p>'
    return ''.join(p(b) for b in t.strip().split('\n\n'))

def doacao_html():
    """Chaves de doação da página Sobre. Ficam fora do código: nas variáveis de ambiente GUIA_PIX e GUIA_PAYID,
    ou no arquivo pessoal ~/.guia-doacoes (linhas GUIA_PIX=... e GUIA_PAYID=...), fora da pasta do site."""
    val = {k: os.environ.get(k, '').strip() for k in ('GUIA_PIX', 'GUIA_PAYID')}
    arq = os.path.join(os.path.expanduser('~'), '.guia-doacoes')
    if not all(val.values()) and os.path.exists(arq):
        for ln in open(arq, encoding='utf-8'):
            k, _, v = ln.partition('=')
            if k.strip() in val and not val[k.strip()]: val[k.strip()] = v.strip()
    pix, payid = val['GUIA_PIX'], val['GUIA_PAYID']
    if not (pix and payid):
        sys.exit('Faltam as chaves de doação: defina GUIA_PIX e GUIA_PAYID no ambiente ou no arquivo ~/.guia-doacoes.')
    return L(f'<p>Se quiser apoiar com dinheiro, qualquer valor ajuda a manter o guia no ar e atualizado:</p><ul><li><strong>No Brasil</strong>, por Pix: <code>{e(pix)}</code></li><li><strong>Na Austrália</strong>, por PayID: <code>{e(payid)}</code></li></ul>',
             f'<p>If you would like to support with money, any amount helps keep the guide online and up to date:</p><ul><li><strong>In Brazil</strong>, by Pix: <code>{e(pix)}</code></li><li><strong>In Australia</strong>, by PayID: <code>{e(payid)}</code></li></ul>')
PAGINAS = []
BUSCA = []

# ---------- leitura do catálogo ----------
CORES = {'A': '#b8460f', 'B': '#7b3fa0', 'C': '#2f7d12', 'D': '#1d63b8', 'E': '#b0306e', 'F': '#0b7268', 'G': '#8a6100', 'H': '#4a46c2', 'I': '#c22f2f', 'J': '#5e6c0e', 'K': '#0a6f8f', 'L': '#8a4d2c', 'M': '#7a4a6e', 'N': '#46607a'}  # uma cor forte por família; a versão pastel sai do CSS (color-mix)

def texto(el): return ''.join(el.itertext()).strip()
def linhas(tab): return [[texto(c) for c in r.findall('cell')] for r in tab.findall('row')]
# Argumentos iguais vivem na mesma página: código absorvido -> (código que fica, falha que junta os dois).
UNIDOS = {
    'B90': ('B4', 'Ainda são mortos jovens; rótulos têm pouca relação com a prática, e mudar a escala não muda a natureza do ato'),
    'K90': ('K4', 'A indústria existe para atender o consumo: sistema e consumidor se sustentam mutuamente'),
    'F90': ('D7', 'Usa quem não tem alternativa para justificar quem tem; o veganismo já inclui "na medida do possível e praticável"'),
    'E90': ('E3', 'Autorrefutante e aplicado seletivamente; confunde gosto com afirmação sobre dano a terceiros'),
    'J90': ('J2', 'Barreira real para alguns, que não se aplica a quem faz a objeção; e muitas culturas têm tradições vegetarianas antigas'),
    'K91': ('K1', 'Raciocínio de expectativa: a elasticidade é menor que 1, mas positiva, e menos compra gera menos produção'),
}

def codigos(s):
    """'C1 a C11, G3' vira a lista de códigos, expandindo os intervalos e trocando os unidos pelo código que ficou."""
    out = []
    s = re.sub(r'"[^"]*"|“[^”]*”|‘[^’]*’', '', html.unescape(s))  # títulos entre aspas não contam ('G4 "Se precisa suplementar B12…"' é só G4)
    for m in re.finditer(r'([A-N])(\d{1,2})(?: a \1(\d{1,2}))?', s):
        ini, fim = int(m[2]), int(m[3] or m[2])
        out += [f'{m[1]}{n}' for n in range(ini, fim + 1)]
    return list(dict.fromkeys(UNIDOS[c][0] if c in UNIDOS else c for c in out))

cat = ET.parse(os.path.join(ROOT, 'data', 'catalogo.xml')).getroot()
FAMILIAS, ARGS, FALACIAS, VIESES, CADEIAS = {}, {}, [], [], []
atual = None
for no in cat:
    if no.tag == 'paragraph' and no.get('heading'):
        atual = texto(no)
    elif no.tag == 'table':
        ls = linhas(no)
        cab = ls[0]
        if cab[:3] == ['Parte', 'Código', 'Família']:
            for p, c, nome, perg, n, erro in [l for l in ls[1:] if l[1]]:
                FAMILIAS[c] = dict(c=c, parte=p, nome=nome, perg=perg, n=int(n), erro=erro, args=[], cor=CORES[c])
        elif cab[0] == 'Código':
            for c, arg, formas, falha in ls[1:]:
                fam = c[0]
                d = dict(c=c, frase=arg.strip('"“”'), formas=[f.strip().strip('"“”') for f in formas.split(';')], falha=falha, fam=fam, slug=c.lower())
                ARGS[c] = d; FAMILIAS[fam]['args'].append(d)
        elif cab[0] == 'Falácia':
            FALACIAS = [dict(n=l[0], d=l[1], aparece=l[2], cods=codigos(l[2])) for l in ls[1:]]
        elif cab[0] == 'Viés':
            VIESES = [dict(n=l[0], d=l[1], aparece=l[2], cods=codigos(l[2])) for l in ls[1:]]
        elif cab[0] == 'Cadeia':
            CADEIAS = [dict(n=l[0], cods=codigos(l[1]), fim=l[2]) for l in ls[1:]]
assert len(ARGS) == 150
# A reorganização de 2026-11-14 mudou argumentos de família; a contagem passa a vir dos próprios argumentos.
for f in FAMILIAS.values(): f['n'] = len(f['args'])
for velho, (novo, falha) in UNIDOS.items():
    v, n = ARGS.pop(velho), ARGS[novo]
    n['formas'] += [v['frase']] + v['formas']
    n['falha'] = falha
    FAMILIAS[v['fam']]['args'].remove(v)
    FAMILIAS[v['fam']]['n'] -= 1
# Famílias acrescentadas depois do doc original. M: o critério da senciência além da exploração (animais selvagens, novas mentes, futuro).
FAMILIAS_NOVAS = [
    ('M', 'IND', 'Ex-veganos: por que desisti', 'Ter desistido muda o que é certo?', 'Lógico e moral (da experiência pessoal à conclusão moral)'),
    ('N', 'DIR', 'Animais selvagens, novas mentes e o futuro', 'Devemos ajudar, e não só deixar de prejudicar?', 'Moral (viés de omissão e apelo à natureza)'),
]
for c, p, nome, perg, erro in FAMILIAS_NOVAS:
    FAMILIAS[c] = dict(c=c, parte=p, nome=nome, perg=perg, n=0, erro=erro, args=[], cor=CORES[c])
# A família I ganhou cães de trabalho e criação de raça (2026-11-15): o nome passa a incluir trabalho e companhia.
FAMILIAS['I']['nome'] = 'Outros usos: testes, vestuário, lazer, trabalho e companhia'
# Frases que o público usa para argumentos que já têm capítulo: entram como formas, sem duplicar a página.
FORMAS_EXTRA = {'A15': ['Um cachorro consegue escrever uma sinfonia?'], 'C1': ['Temos dentes caninos, então fomos feitos para comer carne', 'Se não fosse para comer carne, não teríamos caninos', 'O ser humano é carnívoro por natureza'], 'I11': ['A seda é um tecido natural e nobre, melhor que o sintético', 'Para fazer seda, ninguém mata nada'], 'I3': ['Veganos não deveriam tomar vacinas ou remédios', 'Vacina tem ovo, então vegano não pode tomar', 'O soro antiofídico vem de cavalos, então vegano não pode usar'], 'I10': ['Lã é natural, o sintético é plástico'], 'I12': ['Comprar mel ajuda a salvar as abelhas', 'Mel é saudável e natural, não tem nada de errado'], 'F9': ['Você comeria o ovo de uma galinha criada em casa, que é um pet?', 'E se a galinha for meu pet?'], 'B4': ['Com gaiolas maiores, o problema está resolvido', 'Se as gaiolas forem maiores, tudo bem', 'Galinhas livres de gaiola estão bem'], 'I15': ['Os recintos hoje são maiores, os animais estão bem'], 'A12': ['Somos todos naturalmente enviesados: protegemos nossa família, nossa espécie, nossa nação, e o veganismo é uma ilusão'], 'E3': ['Temos que respeitar as diferentes visões'], 'A7': ['Veganos tratam animais como humanos'], 'D7': ['Veganos querem impor o veganismo aos indígenas'], 'C2': ['Nosso corpo é desenhado para comer carne'], 'J2': ['Veganismo é classista e elitista, não é acessível para a população mais pobre'], 'N22': ['Temos que priorizar quem está no presente', 'Primeiro quem já existe'], 'N26': ['Sencientistas discutem cenários impossíveis ou muito distantes'], 'N10': ['Sencientistas querem brincar de Deus'], 'L21': ['Veganos preferem animais a pessoas'], 'J15': ['Acabar com a pecuária seria ruim para a economia, muita gente perderia emprego'], 'L7': ['Veganismo é lavagem cerebral'], 'J22': ['Não existe vegano de direita'], 'F11': ['Os freegans comem carne do lixo, e isso não financia ninguém'], 'F6': ['E os piolhos, as pulgas e os carrapatos?', 'Onde você traça a linha?'], 'H2': ['Plantações também matam animais'], 'L34': ['Para cada vegano que não comer, eu vou comer o dobro']}
# O antigo F7 'Matar insetos nos protege' foi unido ao F6 em 2026-11-19: a frase e as formas dele viram formas do F6
FORMAS_EXTRA.setdefault('F6', []).extend(['Matar insetos nos protege', 'Pernilongo eu mato mesmo, é questão de saúde', 'Escorpião dentro de casa tem que matar', 'Inseto é praga, tem que dedetizar tudo'])
FORMAS_EXTRA.setdefault('I28', []).append('A caça de troféu financia a conservação')  # título trocado para caça esportiva em 2026-11-20
FORMAS_EXTRA.setdefault('E1', []).append('Temos o direito de comer animais')  # Nobis: petição de princípio
FORMAS_EXTRA.setdefault('J19', []).append('A indústria vegana está tentando te manipular')
# Mais formas, levantadas em listas de mitos antiveganos (2026-11-15)
for _c, _fs in {
    'A1': ['Não dá para saber o que se passa na cabeça de um bicho', 'Animal é uma máquina, não sente nada', 'Bicho é como um robô, só reage', 'Só posso ter certeza de que eu sinto'], 'A4': ['Pior é a planta, que nem pode fugir', 'Se defendem a vida, por que matam planta?', 'Planta se defende, então quer viver'],
    'A7': ['Isso é só pena de bicho fofinho', 'Veganismo é mais emoção que razão'], 'A9': ['Animais são menos evoluídos que nós'], 'A99': ['Para o boi tanto faz estar vivo ou morto'],
    'A20': ['Abate não é assassinato'], 'A21': ['A vaca te mataria se tivesse chance'], 'A22': ['Ética é coisa de humano, não de bicho'],
    'B1': ['Quase todo matadouro é limpo e sem dor'], 'B3': ['O bicho vive melhor na fazenda que solto'], 'B8': ['Na fazenda o bicho é tratado como rei'],
    'C1': ['Ser vegetariano vai contra a nossa biologia'], 'C2': ['A gente nem digere celulose'], 'C4': ['Sem carne, a evolução teria parado', 'Comer carne é o auge da evolução'],
    'C9': ['Se não matarmos, morremos'], 'C10': ['Esses bichos nasceram para morrer mesmo'], 'C12': ['Vai sobrar boi solto pela natureza'], 'C13': ['Temos muito respeito pelos animais de criação'],
    'D10': ['Os animais existem para nos servir'], 'D12': ['Não é o que entra pela boca que contamina o homem'],
    'E1': ['Comer carne não faz mal a ninguém'], 'E3': ['É só mais uma ética entre muitas'], 'E4': ['Comida é comida, não tem nada a ver com ética'], 'E9': ['Um pouquinho de ovo no bolo não faz mal'],
    'G4': ['Vegano vive à base de suplemento', 'B12 só existe na carne'], 'G6': ['Sem leite, vegano vai quebrar os ossos'], 'G10': ['Saiu na notícia: bebê de veganos morreu desnutrido'],
    'G12': ['Vegano é tudo magrelo, não consegue engordar'], 'G16': ['O homem das cavernas comia carne'], 'G18': ['Sem soja e carne falsa, vegano não se nutre'],
    'H7': ['Arroto de vaca não esquenta o planeta', 'Se o boi polui, é só comer o boi'], 'H15': ['Com boa gestão, a pecuária fica sustentável', 'A pecuária moderna é mais eficiente, emite menos por quilo'],
    'H19': ['Se ninguém pescar, o mar fica lotado de peixe'], 'I1': ['A pecuária e os testes trouxeram progresso, não dá para abolir'],
    'J1': ['Vegano tem que comprar tudo em loja natural'], 'J5': ['Vegano não pode ir a churrasco'], 'J7': ['Comida vegana é tudo coisa gringa', 'Vegano não pode comer nem um docinho'],
    'J22': ['Isso é lobby de quem ganha com o fim da pecuária'], 'J99': ['O ser humano é cruel por natureza, nunca vai mudar'], 'K1': ['Uma andorinha só não faz verão'],
    'J8': ['Sou flexitariano e poupo os animais', 'Sou reducetariano, como menos carne e já poupo muitos bichos', 'Sou vegano em casa e como de tudo fora'],
    'L2': ['Veganismo é coisa de desocupado'], 'L11': ['Vegano gasta água no banho e nem recicla'], 'L12': ['Até a água que você bebe mata peixe'], 'L25': ['Isso é moda dos hippies dos anos 60'],
}.items(): FORMAS_EXTRA.setdefault(_c, []).extend(_fs)
# Falácias acrescentadas depois do doc original (nome, descrição curta, códigos onde aparecem)
FALACIAS += [dict(n=n, d=d, aparece=ap, cods=codigos(ap)) for n, d, ap in (
    ('Espantalho', 'Distorcer a posição do outro para refutá-la com facilidade', 'A7, C7, D15, E2, E13, F4, G19, J14, L8, L11, L12, L17, L18, L25, L29, L31, L33, N13, N15, N16, N17, N18, N19, N20'),
    ('Apelo ao ridículo', 'Zombar da ideia em vez de responder a ela', 'L2, L3, L4, L34, L35'),
    ('Apelo à ignorância', '"Ninguém provou que não, então é verdade"', 'A1, A2, A4, A16, B17, F7'),
    ('Falsa causa (post hoc)', '"Aconteceu depois, então foi por causa disso"', 'D4, G13, G14, M1, M8, M9'),
    ('Ladeira escorregadia', '"Se aceitar isso, vai acabar em algo extremo"', 'A26, C12, E2, N16'),
    ('Apelo à legalidade', '"É permitido por lei, então é certo"', 'A20, A21, A22, A24, B10, B11, D9, D13, K8'),
    ('Bulverismo', 'Explicar o motivo de alguém pensar algo em vez de mostrar onde ele erra', 'L3, L7, L8'),
    ('Falácia da falácia', '"Esse argumento é ruim, então a conclusão é falsa"', 'L26, L27'),
    ('Equívoco', 'Usar a mesma palavra em dois sentidos diferentes', 'A4, A9, A13, A15, A16, A17, A20, B10, B16, B17, B18, B19, C1, C2, C3, C8, C9, C10, D5, D10, E4, E17, G1, H8, I1, I5, I12, I18, J14, J19, J24, K9, L9, L16, L18, L33, M2, N1, N3, N4, N5, N8, N11, N15, N16, N20, N22'),
    ('Generalização precipitada', 'Tirar uma regra sobre todos a partir de poucos casos', 'A6, A23, B17, F6, G1, G15, I1, J7, K8, L1, L2, L3, L5, L8, L19, L20, L21, L23, L24, L26, L27, L29, L30, L32, L33, L37, M1, M4, M6, M8, M9, N9, N11, N16, N18, N21'),
    ('Apelo ao medo', 'Assustar com consequências exageradas no lugar de dar evidências', 'G5, G9, G10'),
    ('Eufemismo', 'Trocar o nome para que o dano pareça menor', 'B1, B2, I21, I36'),
    # Falácias formais (Nobis, Animals & Ethics 101, p. 41 e 98): a forma é inválida mesmo com premissas verdadeiras
    ('Negação do antecedente', '"Se A, então B; não A; logo, não B". Ex.: "se a pessoa estuda medicina, está na universidade; ela não estuda medicina; logo, não está na universidade". Pode estar em outro curso', 'A9, A13, A21, A22, A27, E7, L20'),
    ('Afirmação do consequente', '"Se A, então B; B; logo, A". Ex.: "se choveu, a rua está molhada; a rua está molhada; logo, choveu". Alguém pode ter lavado a calçada', 'A4, C1, C2'),
)]
# Códigos das falácias do catálogo, recalculados a partir das tabelas "Erros de raciocínio" dos capítulos (2026-11-20)
_COD_FAL = {
    'Apelo à natureza': 'A11, B12, C1, C2, C3, C4, C5, C6, C7, C8, C9, C10, C11, G4, G16, G18, I9, I10, I11, I13, L8, L14, N1, N2, N5, N10, N17',
    'Lei de Hume (do é ao deve)': 'A9, A12, A24, C1, C2, C3, C4, C5, C6, C7, C8, C9, C10, D1, D2, D9, I2, L16, L17, N2, N4, N5',
    'Apelo à tradição': 'D1, D3, D5, D6, D13, I7, I20, J17',
    'Apelo à multidão e à normalidade': 'D2, E4, J12, K10, L25, L28',
    'Apelo à autoridade': 'B9, D8, D10, D11, E8, G15, I2',
    'Critério arbitrário (especismo)': 'A8, A9, A14, A15, A16, A17, A18, A20, A21, E11',
    'Definição persuasiva': 'A8, A20, B1, C6, E4',
    'Petição de princípio': 'A8, A9, A13, A14, A17, A18, A21, A25, A27, C10, E1, N7, N21',
    'Falácia do contínuo': 'A3, F7',
    'Generalização do acidente': 'D7, F1, F3, F7, F9, F10, F11, J2, J18',
    'Falsa dicotomia': 'A1, A2, A3, A15, A26, B1, B3, B16, D5, E5, E14, F1, F10, F12, G18, H7, H10, H12, H14, H16, H18, I1, I5, I6, I8, I13, I22, I28, I30, I31, J3, J4, J5, J12, J14, J16, J20, K4, K5, K6, K7, K10, L14, L21, L24, L31, L32, L35, M3, M5, M6, M7, M8, M9, N5, N6, N7, N9, N10, N12, N13, N15, N16, N17, N18, N24, N26',
    'Falácia do nirvana': 'C7, E10, F5, F8, H2, H3, I3, K5, K10, L11, L12, L13, N12',
    'Tu quoque': 'F5, F6, H1, H2, H4, H5, H6, I3, I35, L11, L12, L13, L14, L15, L16, L17, L19, L20',
    'Ad hominem e envenenamento do poço': 'A7, B14, B15, D15, E7, J18, J21, L1, L2, L3, L4, L5, L6, L7, L8, L11, L19, L25, L26, L27, L29, L30, L31, L37, M6',
    'Culpa por associação': 'J19, J22, L9, L19, L26, N10',
    'Falácia da prioridade': 'H7, J20, L21',
    'Evidência anedótica': 'D4, G13, G14, G16, M1, M10',
    'Cherry picking': 'A1, A2, A9, C1, D8, G5, G8, G16, G17, H5, H9, H11, H13, H16, I2, J19, N25',
    'Falso meio-termo': 'E9, J8',
    'Mudança de questão (red herring)': 'A3, A12, B1, B4, B9, C11, D4, D14, D15, E1, E2, E13, E17, E18, F11, H14, H15, H21, I37, J6, J14, J15, J18, K4, K9, L1, L2, L5, L16, L19, L22, L23, L24, L27, L29, L30, L31, L32, L33, L35, L36, L37, M7, M8, M9, M10',
}
for _f in FALACIAS:
    if _f['n'] in _COD_FAL: _f['aparece'] = _COD_FAL[_f['n']]; _f['cods'] = codigos(_f['aparece'])
_feitas = set()
for c, fs in FORMAS_EXTRA.items():
    if c in ARGS: ARGS[c]['formas'] += fs; _feitas.add(c)
# Argumentos acrescentados depois do doc original, a partir das objeções da coleção Uma Jornada pela Ética Animal (site Senciência e Ética).
NOVOS = [
    ('A13', 'Eu respeito os animais, mas os humanos vêm primeiro', ['Humanos têm dignidade, animais não', 'A vida humana vale mais', 'Animais importam, mas menos'], 'Um status especial que ninguém explica e que não passaria no véu da ignorância: o peso deve depender do tamanho do dano, não da espécie'),
    ('A6', 'Humanos sofrem mais que os animais', ['Humanos sofrem mais porque entendem o que acontece', 'O sofrimento humano é mais profundo'], 'Sofrer mais em alguns casos não autoriza desconsiderar quem sofre menos; e menos cognição muitas vezes significa mais sofrimento e mais vulnerabilidade'),
    ('A23', 'A moral existe para nos proteger uns dos outros', ['A ética foi inventada para autoproteção', 'Animais não podem nos ameaçar, então não entram no acordo'], 'Excluiria também bebês e pessoas vulneráveis; e explicar a origem de uma prática não justifica a prática'),
    ('A11', 'Espécie é biologia, raça é construção social', ['Especismo não é como racismo', 'Raça não existe, espécie existe'], 'Um critério biológico pode ser tão injusto quanto um social: o que torna uma discriminação injusta é tratar de forma tendenciosa os interesses de alguém'),
    ('E7', 'Defender os animais é coisa de utilitarista', ['Isso é Peter Singer, e o utilitarismo está errado', 'Só faz sentido numa ética utilitarista'], 'A igual consideração é um princípio formal aceito por teorias rivais; derrubar o utilitarismo não salva o especismo'),
    ('H18', 'Comer insetos é a proteína sustentável do futuro', ['Farinha de grilo é ecológica', 'Inseto não sente, pode criar à vontade'], 'Troca o impacto ambiental por trilhões de vítimas prováveis; há proteínas vegetais igualmente eficientes e sem ninguém para sofrer'),
    ('K7', 'Veganos não deveriam entrar na política, porque a política é suja', ['Política é suja, vegano vai se corromper', 'Quem entra lá vira igual aos outros', 'Causa animal não deve se misturar com partido'], 'Ficar de fora não deixa as decisões limpas, deixa-as para quem já está lá; as conquistas para os animais vieram da política, e o risco de corrupção pede cuidado, não ausência'),
    ('L15', 'Veganos não deveriam assistir a filmes nem jogar jogos violentos', ['Você joga jogo de matar bicho e se diz vegano?', 'Se fosse coerente, vegano não via filme de terror', 'Pode matar animal no videogame, mas não pode comer?'], 'Representar a violência não é praticá-la, e a ficção não tem vítimas; quando um animal foi ferido de verdade na filmagem, a crítica é legítima, e evitar a obra é coerente'),
    ('L14', 'Veganos não deveriam usar inteligência artificial', ['Vegano que usa IA não pode falar de meio ambiente', 'Cada pergunta ao ChatGPT gasta uma garrafa de água', 'Inteligência artificial não é natural, logo veganos deviam ser contra'], 'O veganismo não promete impacto zero, e sim não explorar animais; o custo da IA é real, mas a alimentação pesa muito mais, e "não é natural" não decide nada'),
    ('L26', 'Veganos apoiam pseudociências', ['Vegano acredita em qualquer coisa', 'Veganismo é a porta de entrada para a pseudociência', 'Daqui a pouco vão dizer que vacina faz mal'], 'Há veganos que espalham pseudociência, mas a defesa dos animais se apoia na senciência e no consenso nutricional; julgar uma ideia pelos piores defensores derrubaria qualquer causa'),
    ('F12', 'Você comeria animais se alguém te pagasse bem?', ['E se te dessem muito dinheiro?', 'Por um milhão você comia', 'Todo mundo tem um preço'], 'O mesmo dilema vale para qualquer causa humana e nunca prova que ela é falsa; recusar por princípio é coerente, e aceitar para salvar muito mais vítimas também é'),
    ('B9', 'Zootecnistas cuidam bem dos animais', ['Você acha que sabe mais que um zootecnista?', 'Tem profissional cuidando disso, não é qualquer um', 'Fiz zootecnia, e os animais são muito bem tratados'], 'Cuidam bem dentro do objetivo da profissão, que é a produção; competência técnica não responde se é justo criar animais para matar'),
    ('B15', 'Você não vive na fazenda para saber a verdade', ['Você nunca viu um boi de perto', 'Gente da cidade acha que leite vem da caixinha', 'Vem trabalhar uma semana na roça e depois me fala'], 'O que se critica está nos manuais e normas da própria produção; e atacar quem fala não mostra que o que é dito está errado'),
    ('G1', 'Comer animais é necessário para sobreviver', ['A gente precisa comer carne para viver', 'Sem proteína animal o corpo não aguenta', 'E os povos do Ártico? Lá não tem alface', 'O ser humano é onívoro, isso é biologia'], 'Necessário para quem? Onde a alternativa existe, é escolha, e a definição de veganismo já fala em fazer o possível e praticável; e o argumento concede o princípio que o derruba, porque sem necessidade não há justificativa'),
    ('J21', 'Tem gente morrendo na guerra e vocês se preocupam com animais', ['Tem criança morrendo e você posta foto de cachorro', 'Numa hora dessas, falar de animal é falta de respeito', 'Primeiro as pessoas, depois os bichos', 'Vocês só se comovem quando a vítima tem quatro patas'], 'Os animais são vítimas da mesma guerra; o custo de ajudá-los é muito menor do que a frase supõe, e existir um custo não decide nada, já que isso vale para todo uso de recurso'),
    ('N17', 'Sencientistas querem acabar com os predadores', ['Vocês querem matar os leões', 'Querem um mundo sem predador, isso é loucura', 'Vão dar ração vegana para a onça?', 'E quem vai controlar a população dos herbívoros depois?'], 'Matar predadores é o que a posição rejeita, também por um motivo ecológico; o que existe é pesquisa de longo prazo sobre reduzir a predação sem causar dano'),
    ('N23', 'Temos que nos preocupar com os humanos do futuro, não com os animais', ['Penso no mundo que vou deixar para os meus netos', 'Futuro é dos nossos filhos, não das galinhas', 'Sustentabilidade é sobre as próximas gerações'], 'Já aceitou a parte difícil, que seres futuros contam; falta dizer por que, chegado o futuro, só os humanos de lá contariam, e a maioria de quem vai sentir não será humana'),
    ('N24', 'Não há como traçar estratégias de longo prazo, pois não podemos prever um futuro distante', ['Ninguém sabe como vai ser daqui a cem anos', 'Isso é chute com cara de plano', 'Vamos resolver o que está na nossa frente'], 'Vale contra planos que dependem de acertar um cenário, não contra ações que valem em quase todos; e a incerteza corta dos dois lados'),
    ('N25', 'O futuro com certeza será melhor, não precisamos nos preocupar tanto', ['A humanidade sempre evoluiu', 'Daqui a cem anos ninguém mais vai comer animais', 'A carne cultivada resolve isso', 'Vocês são pessimistas, o mundo nunca esteve tão bom'], 'O progresso moral não é automático: cada avanço teve quem o fizesse; e com os animais a tendência recente é contrária, porque o poder cresceu sem que a consideração acompanhasse'),
    ('A5', 'Existem diferentes graus de consciência, os animais menos conscientes importam menos', ['Uma minhoca não é um cachorro', 'Nem todo animal é igual, tem bicho e bicho', 'Quanto mais simples o cérebro, menos importa', 'Consciência é uma escala, e a gente está no topo dela'], 'Mentes diferem em perfil, não em posição numa régua única; o critério, aplicado a humanos, rebaixaria bebês e pessoas com deficiência cognitiva; e um peso menor continua pesando mais que o sabor de um prato'),
    ('A99', 'Os animais não sabem que vão morrer, então não tem problema matá-los', ['Eles não sofrem com a ideia da morte', 'O animal vive o presente, não faz planos', 'Não tem noção de futuro, então não perde nada'], 'O mal da morte é o que ela tira, não o medo dela: o mesmo raciocínio autorizaria matar bebês, pessoas com demência ou quem está dormindo'),
    ('F8', 'E se descobrirem que as plantas sentem?', ['Aí vocês vão comer o quê, pedra?', 'Se tudo sente, por que não comer carne?'], 'Mesmo nesse cenário, comer plantas causaria menos dano, porque os animais comem muito mais plantas; não poder zerar o dano não torna tudo equivalente'),
    ('F10', 'Você comeria um animal que morreu de causas naturais?', ['E se o boi morreu de velhice?', 'Então come o cachorro atropelado na rua também', 'Se não comeria, é frescura'], 'Ninguém foi morto, por isso o problema moral é bem menor; mas essa carne não chega ao mercado, e recusar comer um corpo pode ser respeito, como fazemos com humanos'),
    ('G19', 'Frugivorismo não é saudável, então o veganismo também não é', ['Quem só come fruta fica doente', 'Veganismo é comer fruta e salada'], 'Veganismo não é frugivorismo: a dieta só de frutas é arriscada, mas uma alimentação vegana variada e planejada, com B12, é considerada adequada'),
    ('G20', 'Veganismo é transtorno alimentar disfarçado', ['Veganismo é anorexia com desculpa', 'Viu aquela vegana que morreu?', 'Ortorexia é a doença dos veganos'], 'A associação existe, mas o transtorno costuma vir antes da dieta; veganos da comunidade não têm mais sinais de transtorno, e a causa de uma tragédia é a doença'),
    ('L2', 'Vegano é tudo hippie', ['Bicho-grilo, natureba, paz e amor', 'Vai abraçar uma árvore'], 'Estereótipo e ataque à pessoa: o sofrimento dos animais não depende do estilo de vida de quem o aponta'),
    ('E13', 'Ele come carne, mas é uma pessoa boa', ['Conheço gente ótima que come carne', 'Minha avó come carne e é a pessoa mais bondosa do mundo', 'Você está chamando todo mundo de mau?'], 'Confunde julgar a pessoa com julgar o ato: gente boa também participa de injustiças aceitas pelo costume'),
    ('L35', 'Minha comida caga na sua', ['Meu churrasco humilha sua salada', 'Comida de verdade é a minha'], 'Provocação, não argumento: prazer de paladar não pesa contra a vida de alguém, e muita comida vegana é a mesma comida de sempre'),
    ('L31', 'Defender os animais é apelo emocional, não argumento', ['Isso é sentimentalismo, vocês não têm argumento', 'Vídeo de bichinho chorando não é argumento', 'Fatos não se importam com seus sentimentos'], 'Os argumentos pelos animais partem de critérios e de fatos sobre a senciência, e a defesa do consumo também se apoia em emoções como prazer, hábito e apego'),  # do livro de Cochrane, 2026-11-20
    ('L32', 'Defender os animais é moralismo de classe média', ['Isso é coisa de quem não tem problema de verdade', 'Proteção animal é moral burguesa que desvia da luta de classes', 'Vegano é burguês com culpa'], 'Recusar carne não é coisa só de ricos, a classe de quem defende uma ideia não decide se ela é certa, e cuidar dos animais não tira cuidado dos humanos'),  # do livro de Cochrane, 2026-11-20
    ('L37', 'Eu odeio veganos', ['Não suporto vegano', 'Vegano é a pior raça que existe', 'Odeio esse povo que não come carne'], 'Ódio não é argumento: costuma ser a defesa de uma identidade e de um hábito ameaçados, e se volta contra quem só pede menos sofrimento para as vítimas'),
    ('L36', 'Olha o que você está perdendo', ['Foto de churrasco nos comentários de um post vegano', 'Hmm, picanha. Tá com inveja?'], 'Mostrar o prato não responde à pergunta sobre quem virou o prato; a tentação não torna o ato justo'),
    ('D12', 'Minha religião aprova o consumo de animais', ['Minha religião permite', 'Se Deus não quisesse, não teria feito os animais de carne', 'Veganismo vai contra a Bíblia'], 'Permitir não é obrigar, e as próprias tradições religiosas proíbem o sofrimento desnecessário, que a produção atual causa em massa'),
    ('D14', 'Vou pagar pelos meus erros na próxima vida', ['Vou pagar na próxima encarnação', 'Isso é entre mim e o meu carma', 'Deus vai me julgar, não você'], 'A frase admite o erro e adia a conta, mas quem paga agora é o animal; as tradições do carma ensinam a não violência'),
    ('J16', 'Eu vivo disso, é o sustento da minha família', ['Você vai pagar as minhas contas?', 'Meu pai e meu avô criaram gado'], 'A dependência econômica explica a dificuldade de mudar, mas não torna a atividade justa; a saída é uma transição planejada e com apoio'),
    ('M1', 'Deixei de ser vegano porque comecei a me sentir mal', ['Meu corpo sente falta de carne, me sinto mal', 'Deixei de ser vegano por causa da energia', 'Voltei a comer carne e melhorei'], 'O mal-estar é real, mas raramente investigado: costuma vir de comer pouco, de falta de B12 ou de planejamento, e tem solução sem produtos animais'),
    ('M5', 'Deixei de ser vegano porque estou em outro momento da vida', ['Era uma fase', 'Hoje tenho outras prioridades'], 'A fase da vida muda o que é fácil, e não o que acontece com os animais; uma fase difícil pede ajustes, e não desistir'),
    ('M3', 'Ser vegano dificultava comer na casa dos meus familiares', ['Na casa da minha avó, não tinha o que comer', 'Minha mãe ficava magoada quando eu recusava a comida'], 'O custo social é real, mas tem saídas: conversar antes, levar um prato para dividir, comer o que já é vegano na mesa'),
    ('M4', 'Ser vegano é difícil para quem viaja muito', ['Na estrada, não tem o que comer', 'Em viagem de trabalho, não dá para escolher'], 'A dificuldade de algumas refeições justifica, no máximo, uma exceção real, e não abandonar o veganismo em casa'),
    ('E16', 'Concordo com os veganos, o veganismo é um movimento importante', ['Concordo com vocês, de verdade', 'O veganismo é um movimento importante', 'Apoio a causa', 'Precisamos de mais gente como você', 'Acho lindo o que vocês fazem'], 'Concordar não poupa nenhum animal: reconhecer o erro é necessário, mas não suficiente, e o dever de não causar dano não se terceiriza para o movimento'),
    ('E14', 'Te admiro, mas não consigo', ['Queria ter a sua força de vontade', 'Admiro os veganos, mas não é pra mim'], 'Admirar já é concordar com o ponto moral; difícil não é impossível, e mudar aos poucos, com apoio, funciona'),
    ('M10', 'Eu já fui vegano, sei do que estou falando', ['Também passei por essa fase', 'Fui vegano por anos e não recomendo'], 'Ter sido vegano dá experiência sobre como foi para a pessoa, e não autoridade sobre a questão moral'),
    ('K10', 'Veganos vão ser sempre minoria', ['O mundo nunca vai virar vegano', 'Para que insistir, se ninguém vai mudar?'], 'Ser minoria não torna algo errado nem inútil: mudanças começam com poucos, cada pessoa reduz a demanda, e leis de proteção animal mudam sem maioria vegana'),
    ('L3', 'Veganos são malucos, têm problemas mentais', ['Vegano é tudo maluco', 'Tem que ser doido para chorar por galinha'], 'Ataque à pessoa: a saúde de quem pergunta não muda a resposta, a associação com depressão não mostra causa, e usar transtorno mental como xingamento reforça o estigma'),
    ('L10', 'Criar filhos veganos é impor uma ideologia', ['Impor o veganismo a uma criança é lavagem cerebral', 'Deixa ele escolher quando crescer'], 'Toda família passa valores aos filhos, e servir carne também é escolha dos pais; o que importa é cuidar da saúde da criança e explicar as razões'),
    ('L25', 'Veganismo é só uma dieta da moda', ['Veganismo é modinha', 'É só mais uma dieta, logo passa'], 'Confunde uma posição ética sobre não prejudicar animais com um cardápio escolhido por saúde ou estética'),
    # Família M: o critério da senciência aplicado a quem ninguém explora (animais selvagens), a novas mentes e ao futuro.
    ('N1', 'Os animais selvagens vivem livres e felizes', ['A natureza é um paraíso para os bichos', 'Bicho solto é bicho feliz'], 'Os adultos que vemos são exceção: na maioria das espécies, quase todos os filhotes morrem pouco depois de nascer, de fome, frio, doença ou predação'),
    ('N2', 'Sofrimento e morte fazem parte da natureza', ['A natureza é cruel mesmo, faz parte', 'A natureza não é boa nem má'], 'Doenças também fazem parte da vida humana, e isso nunca foi motivo para não tratá-las; o dano não fica menor para a vítima porque ninguém teve culpa'),
    ('N6', 'Não fomos nós que causamos, então não temos obrigação de ajudar', ['Temos dever de não prejudicar, não de ajudar', 'Problema da natureza não é problema meu'], 'Viés de omissão: ninguém aceitaria esse raciocínio diante de uma criança se afogando ou de vítimas de uma enchente'),
    ('N12', 'É impossível resolver o sofrimento na natureza, é grande e complexo demais', ['São trilhões de animais, não adianta', 'Nunca vamos acabar com a predação'], 'Não poder resolver tudo não é razão para não fazer nada: já vacinamos raposas, resgatamos animais em desastres e podemos pesquisar para fazer mais'),
    ('N9', 'Mexer na natureza é errado, podemos piorar tudo', ['Toda intervenção humana dá errado', 'Deixe a natureza se cuidar'], 'O risco pede estudo e cautela, como na medicina, e não omissão: é a proposta da biologia do bem-estar'),
    ('N8', 'Quem somos nós para interferir na natureza?', ['Bicho selvagem tem que ser livre', 'Ajudar é humanizar os animais', 'Eles vão ficar dependentes'], 'Interferimos o tempo todo, com cidades, agricultura e medicina; e ninguém chama de arrogância socorrer uma pessoa ferida'),
    ('N3', 'Natureza equilibrada é natureza boa para os bichos', ['Espécie invasora tem que ser eliminada', 'Proteger a floresta é proteger os animais'], 'Equilíbrio mede números, não bem-estar; e programas ambientais matam milhares de animais por metas que nunca aceitaríamos para humanos'),
    ('N14', 'Ajudar animais selvagens não é veganismo, é outra pauta', ['Veganismo é só não explorar', 'Primeiro acabe com a pecuária, depois falamos de bicho do mato'], 'Se o que importa é a senciência, o sofrimento não deixa de contar porque não foi causado por nós; e uma causa não impede pesquisar a outra'),
    ('N21', 'Máquinas nunca vão sentir, robôs e IAs não precisam de direitos', ['É só um programa', 'Computador não sofre'], 'Se uma mente artificial um dia sentir, o substrato não importa mais que a espécie; e a incerteza pede precaução antes de criar mentes em massa'),
    ('N10', 'Usar remédios e genética para acabar com o sofrimento é brincar de Deus', ['Isso é eugenia', 'O sofrimento faz parte da condição humana e animal'], 'Já usamos anestesia, vacinas e analgésicos sem chamar isso de brincar de Deus; a questão é segurança e consentimento, não a origem natural da dor'),
    ('N22', 'Quem ainda não nasceu não importa', ['Seres futuros são só possibilidades', 'O futuro que se resolva'], 'Quem nascer vai sentir o que deixarmos: é por isso que enterrar lixo tóxico é errado, mesmo que as vítimas ainda não existam'),
    ('N26', 'Isso é ficção científica, temos problemas reais agora', ['Riscos de sofrimento futuro são paranoia', 'Primeiro os problemas de hoje'], 'Um risco incerto mas imenso pode merecer atenção, e muito do que reduz sofrimento futuro, como ampliar o círculo moral, também ajuda agora'),
    ('N27', 'Trazer de volta espécies extintas é reparar o que destruímos', ['Trouxeram o lobo-terrível de volta, a ciência está desfazendo o estrago', 'A desextinção vai restaurar os ecossistemas', 'Fomos nós que extinguimos, então devemos trazê-los de volta'], 'Uma espécie não sente: a desextinção conta a espécie e deixa de fora os animais criados, os usados no processo e as presas, sem garantir uma vida boa a nenhum deles'),
    # Práticas específicas (2026-11-15): santuários, turismo, esporte, pesca para comer, cães de trabalho e criação de raça; e controle populacional na natureza
    ('I18', 'Santuários de vida selvagem protegem os animais', ['Não é zoológico, é santuário', 'Pegar um coala no colo ajuda a conservação', 'Lá todos os animais foram resgatados'], 'O nome não é regulamentado: muitos "santuários" são zoológicos que reproduzem, vendem e exibem animais; os verdadeiros resgatam, não reproduzem e não deixam o público manusear'),
    ('I19', 'Safáris e passeios com animais são turismo inofensivo', ['Andar de elefante é uma experiência cultural', 'Nadar com golfinhos é contato com a natureza', 'Foto com filhote de leão ajuda a conservação'], 'Observar animais livres a distância é diferente de montar, segurar ou nadar com animais cativos; num estudo de Oxford, 18 de 24 tipos de atração prejudicavam o bem-estar'),
    ('I25', 'Cavalos de corrida e cães de esporte vivem melhor que muita gente', ['Cavalo de corrida é tratado como rei', 'Ninguém maltrata um investimento de milhões', 'Esses animais vivem melhor que muito ser humano'], 'O cuidado dura enquanto o animal rende, as corridas matam e descartam, e a pobreza humana é uma injustiça a corrigir, não uma régua para usar animais'),
    ('I27', 'Pesco o que como, é mais honesto que comprar no mercado', ['Pesquei, levei para casa e comi', 'Pelo menos eu sei de onde vem', "O peixe morre rapidinho fora d'água"], 'Ser honesto sobre um dano não o torna necessário; o peixe fora da água morre por asfixia, com minutos de dor'),
    ('I31', 'Cães-guia e de assistência são bem cuidados e fazem um trabalho importante', ['Vegano também é contra cão-guia?', 'O cão-guia adora trabalhar', 'Cão de terapia agora é exploração?'], 'É um caso de fronteira, discutido com nuance; um caso difícil não torna aceitáveis os fáceis, como a criação para abate'),
    ('I32', 'Cães policiais e farejadores são bem cuidados e salvam vidas', ['Cão farejador de bombas é herói', 'Cão policial é tratado como parte da equipe', 'Prefere que um humano pise na mina?'], 'O cão é posto em risco sem poder escolher, e o cuidado depende da utilidade; um uso que salva vidas não justifica os que não salvam'),
    ('I33', 'Comprar cachorro ou gato de raça não faz mal a ninguém', ['Comprei de criador responsável', 'Adotar é bom, mas eu quero um de raça', 'Raça pura tem pedigree e saúde garantida'], 'A criação comercial usa fêmeas reprodutoras, molda raças com problemas de saúde e compete com a adoção nos abrigos'),
    ('N19', 'Sencientistas defendem controle populacional e antinatalismo para os animais selvagens', ['Querem esterilizar os bichos da floresta', 'São antinatalistas, acham melhor os animais nem nascerem', 'Sencientista quer um mundo sem animais'], 'Em parte é verdade, mas não há resposta pronta: depende de quais animais seriam prejudicados e quais beneficiados, e a posição séria é pesquisar antes de agir'),
    ('B11', 'O transporte de animais vivos é regulamentado e segue normas para garantir o bem dos animais', ['O transporte é regulamentado', 'Tem norma para tudo, até para o tempo de viagem', 'A exportação de gado vivo é fiscalizada'], 'As normas permitem viagens muito longas e são mal fiscalizadas; e, mesmo cumpridas, regulam a viagem de um animal que será morto no destino'),
    # Práticas específicas, segunda rodada (2026-11-15): alimentação, pesquisa, vestuário, entretenimento, trabalho, companhia e as defendidas pelo ambientalismo
    ('B6', 'A vitela aproveita os bezerros que nascem na produção de leite', ['O bezerro nasce de qualquer jeito', 'Vitela é carne de bezerro bem tratado', 'Melhor aproveitar do que jogar fora'], 'O bezerro não nasce de qualquer jeito: nasce porque a vaca precisa parir para dar leite, e a vitela torna o leite mais rentável'),
    ('B12', 'Foie gras é uma iguaria tradicional, e patos comem muito por natureza', ['É tradição da culinária francesa', 'Pato engorda sozinho antes de migrar', 'É uma iguaria de ocasião especial'], 'A ave não come sozinha: é alimentada à força por um tubo, sem precisar, até o fígado adoecer de propósito'),
    ('B13', 'Lagosta cozida viva não sente nada e fica mais fresca', ['Lagosta não sente nada', 'Tem que ser cozida viva, senão estraga', 'O barulho na panela é só ar saindo da casca'], 'Há evidência séria de dor em crustáceos; o Reino Unido os reconheceu como sencientes, e a Suíça exige atordoamento antes de matá-los'),
    ('I4', 'Cosméticos testados em animais são mais seguros', ['Testado em animal é mais seguro', 'Prefiro saber que não vai me dar alergia', 'Sem teste, como saber se é seguro?'], 'Cosmético não é remédio; a UE proíbe desde 2013 e o Brasil desde 2025, e a segurança é garantida com ingredientes conhecidos e métodos sem animais'),
    ('I5', 'Estudantes de medicina e veterinária precisam praticar em animais', ['Dissecar o sapo faz parte da aula', 'Você quer ser operado por quem nunca praticou?', 'Sem aula prática com animal, o curso fica fraco'], 'Revisões sistemáticas mostram que métodos sem dano ensinam tão bem ou melhor; dá para praticar em tecido vivo sem matar animais saudáveis'),
    ('I6', 'Órgãos de porco vão salvar milhares de vidas', ['Um coração de porco pode salvar uma vida', 'Você deixaria uma criança morrer para salvar um porco?', 'Já comemos porco, por que não usar o coração?'], 'A falta de órgãos é real, mas há caminhos sem criar animais para retirar órgãos: doação humana, órgãos artificiais e cultivados'),
    ('I7', 'A medicina tradicional usa partes de animais há milênios', ['Se não funcionasse, ninguém usaria há tanto tempo', 'É a cultura deles, quem somos nós para criticar?', 'Bile de urso tem efeito comprovado'], 'Ser antigo não prova eficácia; ursos ficam presos por anos pela bile, e o composto útil já é sintetizado'),
    ('I9', 'Casaco de pele é natural e vem de fazendas regulamentadas', ['Pele é natural, sintético é plástico', 'Um casaco de pele dura a vida inteira', 'Couro de crocodilo de fazenda não é caça'], 'Os animais vivem em gaiolas de arame, o impacto ambiental da pele é alto, e vários países proibiram as fazendas'),
    ('I11', 'Seda e plumas são naturais e não fazem mal aos animais', ['A pena sai sozinha', 'Bicho-da-seda é só uma lagarta', 'Edredom de pluma é natural'], 'Na seda comum o bicho-da-seda é fervido no casulo, e arrancar penas de aves vivas causa dor, segundo a EFSA'),
    ('I24', 'Animais em filmes, publicidade e vídeos são atores treinados e bem cuidados', ['Nenhum animal foi ferido, está escrito no fim do filme', 'O cachorro do comercial é tratado como estrela', 'Olha que fofo esse bicho exótico'], 'O selo tem falhas documentadas, vídeos de exóticos estimulam o comércio, e efeitos digitais substituem o uso'),
    ('I30', 'A carroça é o sustento do carroceiro, e o cavalo é bem cuidado', ['É o ganha-pão do carroceiro', 'A charrete é tradição da cidade', 'Vocês se importam mais com o cavalo que com o pobre'], 'A renda do trabalhador é real; a saída é trocar o cavalo por um veículo, com apoio, e não manter o animal no asfalto'),
    ('I34', 'O passarinho nasceu na gaiola, solto ele não sobrevive', ['O passarinho canta porque está feliz', 'É ave legalizada, com anilha', 'Meu papagaio vive mais em casa que na natureza'], 'Isso pede cuidar bem da ave que já existe, e não comprar ou criar outras para viver presas; o mercado alimenta o tráfico'),
    ('I23', 'Os animais do circo são bem tratados e fazem parte da família', ['Os animais são da família do circo', 'Sem os animais, o circo perde a tradição', 'As crianças só veem um elefante no circo'], 'Vínculo não é bem-estar; a vida itinerante não atende às necessidades desses animais, e mais de 40 países restringem'),
    ('I36', 'A coleira de choque é só um estímulo, não machuca o cachorro', ['É só uma vibração, não machuca', 'Era isso ou os vizinhos iam reclamar', 'É uma ferramenta de comunicação'], 'Ela funciona porque incomoda, não trata a causa do latido, e o treino com recompensa funciona tão bem ou melhor'),
    ('I13', 'O carmim é um corante natural, melhor que os artificiais', ['É corante natural, melhor que artificial', 'É só um inseto, ninguém liga', 'Corante de cochonilha não faz mal a ninguém'], 'Natural não quer dizer sem vítimas: são cerca de 70 mil cochonilhas mortas por meio quilo de corante, e há vermelhos naturais de beterraba, páprica e frutas'),
    ('I14', 'Eu só uso produtos cruelty free', ['Tem o coelhinho, então está tudo certo', 'Só compro produtos não testados em animais', 'Minha maquiagem é livre de crueldade'], 'O selo costuma tratar só de testes: o produto pode conter carmim, lanolina, cera de abelha, colágeno e outros ingredientes de animais explorados e mortos'),
    ('J3', 'Taxar a carne ou cortar subsídios prejudica os mais pobres', ['Imposto na carne é tirar comida do pobre', 'A carne já está cara demais', 'Carne na cesta básica é questão de segurança alimentar'], 'A carne já é artificialmente barata, por subsídios e custos que não paga; o dinheiro pode baratear proteínas vegetais, e há como compensar quem ganha menos'),
    ('F2', 'Então, numa ilha deserta, você mataria uma pessoa para comer?', ['Se a necessidade justifica matar um animal, justifica matar um humano?', 'Se espécie não importa, por que não comer o outro náufrago?', 'Antiespecista que comeria uma galinha na ilha também teria de comer o amigo'], 'Ignora que a necessidade pode apenas desculpar, sem justificar, matar um inocente, humano ou animal, e que nada disso vale para quem tem alternativas'),
    ('H3', 'Ser vegano não basta: quem se importa de verdade só come de horta ou de fazenda sem veneno', ['Se você se importasse de verdade, só comeria o que planta no quintal', 'Vegano de supermercado financia colheitadeira e veneno', 'Pelo princípio do dano desnecessário, a agricultura industrial também é errada'], 'Trata como desnecessário um dano que hoje é plausivelmente necessário para haver comida barata para muita gente, enquanto o dano adicional da pecuária, este sim desnecessário, fica de fora'),
    ('J9', 'Troquei a carne vermelha por frango, que é mais saudável', ['Agora só como carne branca', 'Cortei o boi e o porco, fico no frango e no peixe', 'O médico mandou trocar a carne vermelha por frango'], 'Olha só para a saúde de quem come e ignora que, quilo por quilo, trocar boi por frango envolve cerca de 210 vezes mais animais mortos'),
    ('J10', 'Sou vegetariano pelos animais, já faço a minha parte', ['Sou ovolactovegetariano e poupo os animais', 'Não como carne nenhuma, já não como bicho', 'Só como ovos de galinha caipira'], 'A produção de ovos e leite também mata pintinhos machos, bezerros, galinhas e vacas, e trocar a carne por ovos pode até aumentar as mortes'),
    ('J11', 'Sou pescetariano, troquei a carne por peixe e poupo os animais', ['Só como peixe e frutos do mar, já não como bicho', 'Peixe não conta, ele não sente', 'Troquei a carne por camarão'], 'Peixes são sencientes e muito menores que bois e porcos: a troca costuma multiplicar o número de animais mortos'),
    ('I16', 'Sem os zoológicos, várias espécies já estariam extintas', ['A maioria das espécies que se recuperaram foi salva em cativeiro', 'Os zoológicos guardam alguns de cada espécie e depois reintroduzem na natureza', 'Sem zoológico, muito bicho já tinha sumido'], 'Há casos reais, mas poucos: a reprodução em cativeiro foi ação principal em 13 de 68 espécies recuperadas, a maior parte da conservação vem do habitat, e isso não justifica expor animais de espécies não ameaçadas'),
    ('L13', 'Vegano que compra de empresa com trabalho escravo não é vegano de verdade', ['Você se preocupa com a vaca, mas não com o trabalhador', 'Vegano que usa droga do tráfico financia a morte de gente', 'Veganismo sem justiça para os trabalhadores é hipocrisia'], 'O fundamento do veganismo inclui os humanos e pede evitar também a exploração humana; mas a incoerência não torna aceitável explorar animais, e a cobrança vale para quem não é vegano'),
    ('B17', 'Os animais não ligam, até gostam e, de certa forma, consentem', ['A vaca nem liga de ser ordenhada', 'A galinha bota o ovo e esquece', 'Se não quisessem, fugiriam', 'O porco vem correndo quando me vê, ele gosta', 'O peixe mordeu a isca porque quis'], 'Parecer calmo não é não se importar, e gostar de comida não é gostar de ser morto; consentir exige entender e poder recusar, e a morte é um dano mesmo sem ser percebida'),
    ('N13', 'Teríamos que largar tudo para ajudar os animais selvagens', ['Então eu vou ter que salvar cada formiga?', 'Se for levar isso a sério, não sobra tempo para viver', 'Já é difícil ser vegano, agora querem que eu cuide da natureza inteira'], 'Quem pesquisa e ajuda são profissionais da área; ao público cabem impostos, doações e apoio, como já fazemos com a saúde pública'),  # do livro de Cunha, 2026-11-20
    ('N11', 'Salvar um animal selvagem só prolonga a agonia', ['Você salva hoje e ele morre amanhã de outra coisa', 'Se a vida deles é tão ruim, melhor deixar morrer', 'Se a vida na natureza é sofrimento, a conclusão de vocês é matar todos?'], 'O que faz sofrer costuma ser o que mata, então tratar a causa tira o sofrimento; e parte da ajuda só evita nascimentos'),  # do livro de Cunha, 2026-11-20
    ('N5', 'Ajudar os mais fracos estraga a seleção natural', ['É a seleção natural, só os fortes sobrevivem', 'Se salvar o bicho doente, a espécie enfraquece', 'O predador faz bem à presa, porque elimina os doentes'], 'A seleção favorece quem deixa mais descendentes, não quem vive bem; espécies não sentem, e com humanos essa ideia se chama eugenia'),  # do livro de Cunha, 2026-11-20
    ('N4', 'A natureza é justa, cada animal tem armas para escapar', ['O leão é forte, mas a gazela é rápida', 'Cada bicho nasce preparado para se defender', 'Se a presa fosse tão fraca, já teria sido extinta'], 'A maioria das vítimas são filhotes sem defesa, os predadores escolhem os mais fracos, e uma espécie sobreviver não mostra que cada indivíduo escapa'),  # do livro de Cunha, 2026-11-20
    ('N7', 'Os animais domésticos são responsabilidade nossa, os selvagens não', ['Os domésticos são responsabilidade nossa, os selvagens não', 'Cachorro e gato a gente domesticou, bicho do mato é da natureza', 'Bicho selvagem sabe se virar', 'Primeiro os animais de rua, que são culpa nossa'], 'Uma relação especial pode dar prioridade, mas não apaga o dever com os outros; ajudamos humanos distantes sem relação nenhuma com eles'),  # do livro de Cunha, 2026-11-20
    ('N98', 'Falar de animais selvagens afasta as pessoas do veganismo', ['Isso queima o filme do movimento', 'Primeiro a gente acaba com a pecuária, depois pensa nisso', 'Vocês querem salvar até o mosquito? Aí já é demais'], 'É uma previsão que ninguém mediu; as pesquisas mostram que a maioria já se importa com esses animais, e a forma de falar pode ser cuidadosa'),  # do livro de Cunha, 2026-11-20
    ('D15', 'Ser vegano não faz você mais evoluído espiritualmente', ['Espiritualidade está no coração, e não no prato', 'Evolução espiritual não tem nada a ver com dieta', 'Tem muito vegano arrogante, isso não é evolução'], 'Troca a pergunta: o ponto não é quem está mais evoluído, e sim se causar sofrimento e morte evitáveis a animais inocentes tem justificativa'),  # 2026-11-20
    ('A25', 'Tratar bem os animais é questão de compaixão, não de justiça', ['Ninguém deve ser cruel com os animais, mas isso é consciência de cada um, não assunto de lei', 'Gostar de bicho é bonito, mas direitos são para pessoas', 'Agora o Estado vai fiscalizar como eu trato a minha galinha?'], 'Um dever de compaixão que ninguém pode fazer valer cede a quem quer descumpri-lo, e o critério usado para excluir os animais da justiça excluiria também bebês'),  # do livro de Cochrane, 2026-11-20
    ('L33', 'Defensores dos animais querem acabar com os pets', ['A PETA quer tirar seu cachorro', 'Vegano é contra ter pet', 'Daqui a pouco vão proibir ter gato'], 'Troca parar de criar animais para venda por tirar os animais das casas; muitos defensores vivem com animais adotados, e mesmo os abolicionistas pedem cuidado com os que existem'),  # do livro de Nobis, 2026-11-20
    ('E17', 'Ser vegano é admirável, mas vai além da obrigação', ['Admiro muito, mas não é obrigação de ninguém', 'É coisa de santo', 'Quem é vegano faz mais do que precisa'], 'O supererrogatório vale para ajudas custosas, como doar um rim; deixar de causar dano grave por gosto e conveniência é dever, e não heroísmo'),  # do livro de Nobis, 2026-11-20
    ('I2', 'A ciência mostra que os testes funcionam, então são éticos', ['Quem decide isso são os cientistas', 'Ser contra os testes é ser contra a ciência', 'Os experimentos são aprovados por comitês de ética'], 'Do fato de que algo funciona não se segue que deva ser feito; os dados são mistos, e a pergunta sobre o dano a quem não consente é moral'),  # do livro de Nobis, 2026-11-20
    ('A27', 'Não se pode comparar a vida humana com a de um animal', ['Não dá para comparar gente com bicho', 'Você está comparando o seu cachorro com o meu filho?', 'Vida humana não se compara'], 'Quem diz que não se compara já comparou ao afirmar que a vida humana vale mais; comparar não é igualar, e a proibição só impede de examinar o que fazemos aos animais'),  # do Ética Prática de Singer, 2026-11-20
    ('E18', 'Por que eu deveria ser ético, se não me traz vantagem?', ['O que eu ganho com isso?', 'Os animais não vão me agradecer', 'Cada um cuida de si'], 'Troca a pergunta sobre o certo pela pergunta sobre a vantagem: o dano continua errado mesmo que não compense, e uma vida só para si costuma não satisfazer'),  # do Ética Prática de Singer, 2026-11-20
    ('K8', 'Numa democracia, só vale mudar pela via legal', ['Se quer mudar, que mude a lei', 'Invadir granja é crime, ponto', 'Lugar de protesto é na urna'], 'Os canais legais são o caminho principal, mas a desobediência civil pacífica tem longa história legítima; a violência contra pessoas é outra coisa'),  # do Ética Prática de Singer, 2026-11-20
    ('A26', 'Igualar animais a humanos com deficiência vai rebaixar os humanos', ['Vocês comparam gente com bicho', 'Se um porco vale o mesmo que uma pessoa com deficiência, a pessoa vale o mesmo que um porco', 'Antiespecismo é capacitismo com outro nome'], 'Confunde comparar o critério com comparar o valor das pessoas: a senciência protege todo humano que sente e estende essa proteção aos animais, sem rebaixar ninguém'),  # do Ética Prática de Singer, 2026-11-20
    ('B18', 'O problema é o sofrimento, não o uso', ['Não sou contra usar animais, sou contra a crueldade', 'Se a vaca vive bem, qual o mal de tirar o leite?', 'O problema é a criação industrial, não comer carne'], 'Quase todo uso para alimento termina em morte, que é dano mesmo sem dor, e as práticas reais de carne, leite e ovos não são o uso sem sofrimento que a tese supõe'),  # do livro de Cochrane, 2026-11-20
    ('B19', 'Comer animais não é crueldade, é para se nutrir', ['Não é crueldade, é comida', 'Ninguém mata o boi por maldade', 'Cruel é quem maltrata cachorro, não quem come um bife'], 'A intenção de quem come não muda o que o animal sofre, e a nutrição pode ser obtida sem animais, então esse sofrimento é desnecessário'),  # 2026-11-20
    ('B16', 'É uma troca justa: a gente cuida e alimenta, e eles dão a carne', ['A gente cuida, eles dão a carne', 'Lá fora eles seriam comidos por outro bicho', 'Existe um pacto entre o criador e o animal'], 'Uma troca exige que os dois lados possam recusar; quem protege é quem mata, e o preço é a vida do animal'),
    ('H21', 'Se todo mundo virar vegano, vai ter que desmatar para plantar', ['Não ia ter terra para plantar tanta comida', 'Vão derrubar a floresta para plantar soja para os veganos'], 'É o contrário: os produtos animais ocupam 83% das terras agrícolas e dão 18% das calorias, e uma dieta vegetal reduziria a área em cerca de 76%'),
    ('I37', 'Dar comida vegana para cachorro e gato é maus-tratos', ['Cachorro é carnívoro, não pode ser vegano', 'Impor o seu veganismo ao bicho é maus-tratos'], 'Cães são onívoros e podem ter dieta vegana completa com acompanhamento; para gatos a cautela é justificada, e nada disso muda o prato humano'),
    ('J24', 'Festa só com comida vegana exclui quem come carne', ['Festa sem carne não é festa', 'Merenda vegana é imposição às crianças', 'Segunda sem carne é autoritarismo'], 'Quem come carne pode comer comida vegana, e o vegano não pode comer carne: o cardápio vegano é o único que todos podem comer'),
    ('C13', 'Eu honro os animais que como', ['Agradeço ao animal antes de comer', 'Como com consciência e sem desperdício', 'O animal se oferece, e eu honro esse sacrifício'], 'A gratidão está em quem come e não muda nada para quem é comido; honrar um animal é respeitar o seu interesse em viver'),
    ('D13', 'O sacrifício de animais em rituais religiosos é liberdade de culto', ['É a minha religião, você tem que respeitar', 'O animal é comido depois, não é desperdício', 'O STF já decidiu que é constitucional', 'Proibir o sacrifício é racismo religioso'], 'A liberdade de culto responde se o Estado pode proibir o rito, e não se matar o animal é justo; essa pergunta vale igualmente para o rito e para o matadouro, e criticar só as religiões afro-brasileiras é incoerente'),
    ('I21', 'O animal de rodeio é um atleta bem tratado e só pula por alguns segundos', ['O touro é atleta, é tratado como rei', 'São só oito segundos', 'O sedém não machuca, só faz cócegas'], 'O animal pula porque é provocado pelo sedém e pelas esporas, não escolhe competir, e a própria lei dos rodeios reconhece o risco de crueldade'),
    ('I22', 'O touro de lide vive livre no campo e morre lutando', ['O touro vive como rei e morre lutando', 'Sem as touradas, o touro bravo desapareceria', 'A tourada é arte e patrimônio cultural'], 'A vida boa não justifica uma morte lenta em espetáculo, a luta não é justa porque o touro é enfraquecido antes, e preservar a raça não beneficia nenhum touro'),
    ('H16', 'Couro e lã são mais sustentáveis que os sintéticos, que são plástico', ['Couro vegano é plástico', 'Lã é natural, o sintético polui', 'Couro sustentável, de curtimento vegetal'], 'Couro e lã também têm impacto alto, os números são disputados, e a escolha não é só entre animal e plástico'),
    ('H20', 'Carne de canguru é a carne mais sustentável que existe', ['Canguru é a carne mais ecológica', 'Tem canguru demais, alguém precisa controlar', 'É carne selvagem, livre de criação'], 'Tem menor impacto que a carne bovina, mas vem da caça em escala, com filhotes mortos; alimentos vegetais têm impacto ainda menor'),
    ('H11', 'O gado evita incêndios, é o boi bombeiro', ['Sem boi, o Pantanal pega fogo', 'O gado é o bombeiro do Pantanal', 'Quem tirou o boi causou os incêndios'], 'O efeito é local e disputado; a pecuária também causa desmatamento e queimadas, e há manejo do fogo sem criar animais'),
    ('A28', 'A senciência não é tudo: há danos que não se sentem', ['Há males que não afetam a experiência, então a senciência não é tudo', 'Se fosse só sofrimento, bastava dar anestesia e estava tudo certo', 'O bem-estar inclui preferências e bens objetivos, não só dor e prazer'], 'O critério da senciência diz quem pode ser prejudicado, não que só a dor importa; os danos que não se sentem, como a morte sem dor, continuam caindo sobre alguém que sente.'),  # do Senciência e Ética (Desbancando objeções), 2026-11-27
    ('A29', 'Toda vida tem valor, não só a que sente', ['Toda vida é sagrada, sinta ou não', 'A dor existe só para nos manter vivos; o que vale é a vida', 'O biocentrismo é mais inclusivo, então é mais ético'], 'Valor para quem? Numa planta não há ninguém para quem as coisas vão bem ou mal; a vida importa como meio para as experiências de quem sente, e pôr a vaca no mesmo plano do capim só faz o sofrimento dela pesar menos.'),  # do Senciência e Ética (Desbancando objeções), 2026-11-27
    ('A30', 'O critério da senciência é antropocêntrico', ['Vocês só valorizam a senciência porque os humanos são sencientes', 'Senciocentrismo é só animalismo disfarçado', 'Vocês defendem os animais porque eles se parecem com a gente'], 'O critério não considera os animais por se parecerem conosco: considera os humanos, e todos os outros, porque podem ser prejudicados, e incluiria qualquer mente que sentisse, animal ou não.'),  # do Senciência e Ética (Desbancando objeções), 2026-11-27
    ('K12', 'O motivo tanto faz, saúde e ambiente convencem mais', ['Para os animais tanto faz o motivo; o importante é a pessoa parar de consumir', 'É melhor usar argumentos de saúde e ambiente, que convencem mais', 'Falar de ética afasta; fale de saúde e do planeta'], 'O motivo decide o que vem depois: quem para pela saúde ou pelo clima pode voltar ou trocar o boi por frango e peixe, e não passa a se importar com os animais fora do prato; e não há evidência clara de que esses argumentos convençam mais.'),  # do Senciência e Ética (Desbancando objeções), 2026-11-27
    ('F13', 'Restaurante vegano também dedetiza e mata insetos', ['Veganos também dedetizam', 'O seu condomínio também dedetiza', 'A prefeitura dedetiza a praça e vocês não reclamam', 'Vocês também chamam a dedetizadora'], 'O controle de pragas é exigido por lei de todo serviço de alimentação, e a própria regra manda prevenir antes de usar veneno; a dedetização pública é decidida pelo poder público; e a pecuária também usa inseticida, então escolher a carne não poupa insetos, só acrescenta vítimas.'),  # 2026-11-28
    ('F14', 'Meu lanche vegano veio com queijo por engano, então tanto faz comer', ['Veio com maionese de ovo, mas agora já foi', 'Jogar fora não salva nenhuma galinha', 'Se pode comer quando vem errado, pode comer sempre'], 'Num engano isolado, comer não muda a demanda e jogar fora só desperdiça; mas o que muda algo é avisar o restaurante, e o raciocínio não vale como regra nem para o que está na prateleira ou na festa, onde a escolha faz produzir mais.'),  # 2026-11-28
    ('C14', 'Nunca vamos superar o antropocentrismo', ['O ser humano sempre vai pensar primeiro em si', 'É instinto, não tem como mudar', 'Antiespecismo é utopia'], 'Natural não é inevitável nem certo: a violência também é natural e regras e instituições a reduziram muito; a fronteira da espécie é em boa parte aprendida, e reduzir o dano já vale a pena sem exigir perfeição.'),  # 2026-11-29
    ('D16', 'Defendo a não intervenção em culturas alheias', ['Não cabe a nós dizer o que outra cultura faz com os animais', 'Cada povo com seus costumes', 'Intervir em outra cultura é colonialismo'], 'Ninguém aplica a não intervenção a tudo: apoiamos o fim da escravidão e do casamento infantil; dentro de cada cultura há vítimas e dissidentes, os animais não têm voz, e intervir pode ser diálogo, boicote e apoio a quem luta de dentro, começando pela própria cultura.'),  # 2026-12-04
    ('I38', 'A castração obrigatória não combina com os direitos animais', ['Castrar é mutilar', 'Você esterilizaria uma criança?', 'Os humanos erram e o animal é que paga'], 'Na maioria dos casos os benefícios são maiores, para o animal e para os que nasceriam sem lar; a criança vai decidir sobre a própria reprodução, o animal nunca vai, e não castrar também é decidir por ele; exceções pedem critério veterinário, e responsabilizar os humanos vem junto.'),  # 2026-12-04
    ('K13', 'Cada um ajuda a causa de que gosta, não dá para comparar', ['Cada um com a sua causa, não tem como dizer qual é mais importante', 'Doo para o que toca o meu coração, isso não se compara', 'Melhor ajudar sempre o problema mais grave primeiro'], 'Comparamos causas o tempo todo quando os recursos são limitados, e critérios como escala, negligência e tratabilidade mostram que os animais têm muitas vítimas e quase nenhuma ajuda; a afinidade é legítima, mas não torna a comparação impossível.'),  # do Senciência e Ética (Desbancando objeções), 2026-11-27
]
import novos as _novos_lotes  # lotes de 2026-11-13: dados em data/novos/*.json
NOVOS += _novos_lotes.PT
for c, frase, formas, falha in NOVOS:
    d = dict(c=c, frase=frase, formas=formas, falha=falha, fam=c[0], slug=c.lower())
    ARGS[c] = d; FAMILIAS[c[0]]['args'].append(d); FAMILIAS[c[0]]['n'] += 1
_FAM_ORD = list(FAMILIAS)  # a ordem das famílias no site: N (ex-veganos) vem antes de M (animais selvagens e futuro)
for c, fs in FORMAS_EXTRA.items():  # formas de argumentos acrescentados depois (família M, N, lotes novos)
    if c not in _feitas: ARGS[c]['formas'] += fs
# Argumentos retirados na revisão de 2026-11-20: o conteúdo foi para o argumento que fica, e a frase e as formas viram formas dele.
# None: saiu do catálogo e virou item de "Pare de dizer isso". Os endereços antigos redirecionam (ABSORVIDOS_URL, no fim do build).
ABSORVIDOS = {'J99': 'K10', 'A99': 'B2', 'N98': None}  # A99 é o antigo A20, absorvido antes da renumeração
for _velho, _novo in ABSORVIDOS.items():
    _v = ARGS.pop(_velho, None)
    if not _v: continue
    FAMILIAS[_v['fam']]['args'] = [d for d in FAMILIAS[_v['fam']]['args'] if d['c'] != _velho]
    FAMILIAS[_v['fam']]['n'] = len(FAMILIAS[_v['fam']]['args'])
    if _novo: ARGS[_novo]['formas'] += [x for x in [_v['frase'].rstrip('.')] + _v['formas'] if x not in ARGS[_novo]['formas']]
ORDEM = sorted(ARGS, key=lambda c: (_FAM_ORD.index(c[0]), int(c[1:])))
ARGS = {c: ARGS[c] for c in ORDEM}
# Contagem arredondada para os textos de divulgação (título, descrição, imagem de compartilhamento): "mais de 290". O contador dos filtros continua exato.
MAIS_N = (len(ARGS) - 1) // 10 * 10
MAIS_PT, MAIS_EN = f'mais de {MAIS_N}', f'more than {MAIS_N}'
# Parte de cada argumento (2026-11-22). A família dá o padrão; estes são as exceções.
# Direto: alguma premissa trata do bem ou do mal dos animais, ou de se é justo prejudicá-los (tradição e natureza incluídas).
# Indireto: as premissas tratam de outra coisa: saúde, ambiente, economia, praticidade, eficácia ou quem defende os animais.
PARTE_DIR = ['I7', 'I9', 'I10', 'I11', 'I12', 'I14', 'I17', 'I18', 'I19', 'I20', 'I21', 'I22', 'I23', 'I24', 'I25', 'I26', 'I27', 'I29', 'I30', 'I31', 'I32', 'I33', 'I34', 'I36', 'I37', 'H2', 'H3', 'J8', 'J10', 'J11', 'J23', 'K3']
PARTE_IND = {'C12': 'H', 'D4': 'G', 'D15': 'L', 'E10': 'J', 'E14': 'J', 'F11': 'K', 'N12': 'K', 'N13': 'J', 'N26': 'J'}  # argumento -> família cujo tema e exemplo valem para o aviso de argumento indireto
for _c in list(PARTE_DIR) + list(PARTE_IND): assert _c in ARGS, _c
for _c, _a in ARGS.items():
    _a['parte'] = 'DIR' if _c in PARTE_DIR else 'IND' if _c in PARTE_IND else FAMILIAS[_a['fam']]['parte']
for _f in FAMILIAS.values():
    _f['mista'] = len({x['parte'] for x in _f['args'] if x['c'] in ARGS}) > 1
for f in FAMILIAS.values(): f['args'].sort(key=lambda d: int(d['c'][1:]))

# Endereços legíveis: cada argumento e cada argumento ruim tem a URL da própria frase (melhor no Google).
# Os endereços antigos por código (argumentos/a8.html, ruins/v29.html) viram redirecionamentos no fim do build.
def _slug_frase(s, usados):
    import unicodedata
    base = re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFD', s.lower()).encode('ascii', 'ignore').decode()).strip('-')
    if len(base) > 70: base = base[:70].rsplit('-', 1)[0]
    x, k = base, 2
    while x in usados: x, k = f'{base}-{k}', k + 1
    usados.add(x)
    return x
# Registro de slugs (data/novos/slugs.json): o endereço publicado fica congelado. Título corrigido não muda a URL.
# Argumentos são chaveados pelo código (o script de renumeração reescreve os códigos em data/novos/*.json);
# argumentos ruins, pelo código de origem em tools/ruins.py (o V exibido é renumerado a cada build).
# Código novo ganha slug a partir da frase e entra no registro; código que sumiu vai para "retirados" e vira redirecionamento.
SLUGS_JSON = os.path.join(ROOT, 'data', 'novos', 'slugs.json')
try: _REG = json.load(open(SLUGS_JSON, encoding='utf-8'))
except FileNotFoundError: _REG = {}
for _k in ('pt', 'en', 'pt_ruins', 'en_ruins'): _REG.setdefault(_k, {})
_REG.setdefault('retirados', {})
for _k in ('pt', 'en'): _REG['retirados'].setdefault(_k, {})
import ruins as _ruins_mod
_ID_RUIM = {v: k for k, v in _ruins_mod._novo.items()}  # V exibido -> código de origem
def _registra(sec, itens, lingua, pasta, atuais):
    """itens: (chave, frase ou None). Frase None = ainda sem tradução: usa a chave, sem gravar no registro."""
    reg = _REG[sec]
    for k in [k for k in reg if k not in atuais]:  # argumento removido ou unido a outro: o endereço continua reservado
        _REG['retirados'][lingua][f'{pasta}/{reg.pop(k)}'] = k
    usados = set(reg.values()) | {p.split('/', 1)[1] for p in _REG['retirados'][lingua] if p.startswith(pasta + '/')}
    out = {}
    for k, frase in itens:
        if k not in reg and frase is None: out[k] = None; continue
        volta = next((p for p, x in _REG['retirados'][lingua].items() if x == k and p.startswith(pasta + '/')), None)
        if k not in reg and volta:  # o código voltou (sumiu só por um tempo): recupera o endereço que já tinha
            reg[k] = volta.split('/', 1)[1]; del _REG['retirados'][lingua][volta]
        if k not in reg: reg[k] = _slug_frase(frase, usados)
        out[k] = reg[k]
    return out
_sem_ap = lambda s: s.replace("'", '').replace('’', '')  # they're -> theyre, can't -> cant
SLUG_ARG_PT = {c.lower(): s for c, s in _registra('pt', [(c, a['frase']) for c, a in ARGS.items()], 'pt', 'argumentos', ARGS).items()}
SLUG_ARG_EN = {c.lower(): s or c.lower() for c, s in _registra('en', [(c, _sem_ap(en.ARGS[c][0]) if c in en.ARGS else None) for c in ARGS], 'en', 'argumentos', ARGS).items()}
_r = _registra('pt_ruins', [(_ID_RUIM[r['c']], r['frase']) for r in RUINS], 'pt', 'ruins', _ruins_mod._novo)
SLUG_RUIM_PT = {r['c'].lower(): _r[_ID_RUIM[r['c']]] for r in RUINS}
_r = _registra('en_ruins', [(_ID_RUIM[r['c']], _sem_ap(en.RUINS[r['frase']]['frase']) if r['frase'] in en.RUINS else None) for r in RUINS], 'en', 'ruins', _ruins_mod._novo)
SLUG_RUIM_EN = {r['c'].lower(): _r[_ID_RUIM[r['c']]] or r['c'].lower() for r in RUINS}
open(SLUGS_JSON, 'w', encoding='utf-8', newline='\n').write(json.dumps(_REG, ensure_ascii=False, indent=1) + '\n')
SLUG_ARG, SLUG_RUIM = (SLUG_ARG_EN, SLUG_RUIM_EN) if EN else (SLUG_ARG_PT, SLUG_RUIM_PT)
for _a in ARGS.values(): _a['slug'] = SLUG_ARG[_a['c'].lower()]
REV_ARG = {v: k for k, v in SLUG_ARG.items()}
REV_RUIM = {v: k for k, v in SLUG_RUIM.items()}
def nova_url(s):
    s = re.sub(r'\bargumentos/([a-n]\d{1,2})\.html', lambda m: f'argumentos/{SLUG_ARG.get(m[1], m[1])}.html', s)
    return re.sub(r'\bruins/(v\d{1,2})\.html', lambda m: f'ruins/{SLUG_RUIM.get(m[1], m[1])}.html', s)

# Capítulos do site Senciência e Ética (coleção de Luciano Carlos Cunha) que aprofundam cada argumento.
QE_URL = 'https://sentienceandethics.org/pt/'
from qe_caps import QE_CAPS
QE = {
    'N1': [(7, 3), (7, 1)],
    'N2': [(7, 15), (7, 16), (7, 13)],
    'N6': [(7, 5), (7, 21), (7, 4)],
    'N12': [(7, 25), (7, 26), (7, 28)],
    'N9': [(7, 24), (7, 19), (7, 27)],
    'N8': [(7, 6), (7, 7), (7, 10), (7, 11), (7, 12)],
    'N3': [(5, 5), (5, 8), (5, 9)],
    'N14': [(7, 9), (7, 22), (7, 35)],
    'N21': [(9, 12), (6, 3)],
    'N10': [(7, 28), (7, 31)],
    'N22': [(9, 2), (9, 3)],
    'N26': [(9, 1), (9, 5), (9, 7)],
    'N20': [(4, 19), (2, 13)],
    'N18': [(7, 30), (7, 26)],
    'A15': [(1, 4)], 'A9': [(1, 14)], 'A16': [(1, 4)], 'A17': [(1, 3)], 'A1': [(2, 3), (2, 4)], 'A2': [(2, 4), (2, 13), (6, 8)],
    'A21': [(1, 10)], 'A20': [(1, 4)], 'A22': [(1, 10), (1, 11)], 'A8': [(1, 2), (2, 2)], 'A18': [(1, 6), (2, 2)], 'A19': [(1, 5)],
    'A12': [(1, 8)], 'A4': [(4, 4), (6, 21)], 'A3': [(6, 6), (2, 13)], 'B2': [(3, 1), (3, 2), (3, 4), (3, 10), (3, 13)],
    'A24': [(4, 17)], 'A10': [(6, 13), (5, 10)], 'A7': [(6, 2)], 'A14': [(1, 14), (6, 16)],
    'A13': [(1, 14), (1, 1)], 'A6': [(2, 9)], 'A23': [(1, 12)], 'A11': [(1, 7)],
    'B1': [(4, 1), (4, 2)], 'B4': [(4, 1)], 'B3': [(4, 6)], 'B7': [(3, 8), (4, 7)], 'B10': [(4, 17), (8, 11)],
    'C1': [(4, 5), (1, 8)], 'C5': [(4, 5)], 'C9': [(1, 8)], 'C6': [(1, 8)],
    'D1': [(1, 9)], 'D6': [(1, 9)], 'D10': [(1, 13), (1, 3)], 'D9': [(4, 17)], 'D8': [(1, 13)],
    'E1': [(4, 18)], 'E3': [(1, 15), (1, 11)], 'E5': [(1, 15)], 'E6': [(2, 7), (11, 6)], 'E7': [(2, 7), (11, 6)],
    'F6': [(7, 30)],
    'F8': [(6, 21), (4, 4)],
    'F1': [(4, 8)], 'F3': [(4, 8), (2, 8)], 'F4': [(7, 1)], 'F7': [(2, 13)],
    'G2': [(4, 9)], 'G10': [(4, 9)], 'H2': [(4, 14)], 'H19': [(5, 8)], 'H15': [(5, 1)], 'H18': [(4, 19)],
    'I1': [(4, 20)], 'I3': [(4, 20)], 'I12': [(4, 19)],
    'J1': [(4, 10)], 'J2': [(4, 10)], 'J15': [(4, 12)], 'J13': [(4, 12)], 'J23': [(4, 11)], 'J20': [(4, 16)],
    'K1': [(4, 13)], 'K11': [(8, 12)], 'K6': [(8, 11)], 'L21': [(4, 16)], 'L25': [(4, 3)],
}
ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII']
def qe_bloco(c):
    if c not in QE: return ''
    def item(k):
        t, u = (en.qe(*k) if EN else None) or (QE_CAPS[k][0] + L('', ' (in Portuguese)'), QE_URL + QE_CAPS[k][1])
        return f'<li><a href="{u}" {EXT}>{e(t)}</a> <small>Vol. {ROMANOS[k[0] - 1]}, cap. {k[1]}</small></li>'
    itens = ''.join(item(k) for k in QE[c])
    return f'<div class="qe"><h2 id="aprofunde">Aprofunde no <span class="qe-nome">Senciência e Ética</span></h2><p>Capítulos da coleção <em>Uma Jornada pela Ética Animal</em>, em acesso aberto, que discutem este argumento com mais detalhe:</p><ul>{itens}</ul></div>'
# Cadeia acrescentada depois do doc original, com argumentos novos (2026-11-15)
CADEIAS.append(dict(n='Consumo consciente', cods=['I14', 'B4', 'B16', 'C13', 'B3', 'B2'], fim='A8 ("são só animais") e J6 ("carne é gostosa")'))
CADEIAS_LONGAS = [('Conversa informal', 'Começa na Parte DIR, foge para a IND e volta à DIR.', ['C1', 'C5', 'G2', 'G4', 'H1', 'H2', 'L12', 'K1', 'E1']),
                  ('Debate filosófico', 'Fica toda na Parte DIR.', ['B1', 'B2', 'A15', 'A18'])]
RAIZES = ['A8', 'J6', 'E15']
# A imagem de compartilhamento muda com o desenho e com o número de argumentos. As redes
# guardam a imagem pelo endereço, então ele precisa mudar junto, ou elas mostram a antiga.
VER_IMG = _h.md5(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icones.py'), 'rb').read()
                 + str(len(ARGS)).encode()).hexdigest()[:8]

# ---------- leitura dos capítulos ----------
def limpa(s):
    """Tira do texto público as notas de rascunho do doc original."""
    s = re.sub(r'Formato autor-data provisório[^.]*\.\s*', '', s)
    s = re.sub(r'Provisional author-date format[^.]*\.\s*', '', s)
    s = s.replace('Os links indicam as fontes conferidas na redação deste capítulo.', 'Os links levam às fontes conferidas na redação deste capítulo.')
    s = re.sub(r'\b[Cc]itad[oa]s? de memória(, sem consulta à fonte)?', 'fonte ainda não conferida', s)
    s = s.replace(' (Documento do projeto.)', '').replace('. (Documento do projeto.)', '.')
    s = s.replace('Documento do projeto', 'Livro de referência deste guia')
    s = re.sub(r'\b([Uu]m|[Ee]ste|o|do) livro (que acusa|honesto|não|faz)', lambda m: f'{m[1]} guia {m[2]}', s)
    s = s.replace('enfraqueceria o livro', 'enfraqueceria o guia').replace(' do livro: escolhe-se', ' do guia: escolhe-se')
    if s[:1] == 'f' and s.startswith('fonte ainda'): s = 'F' + s[1:]
    return s

COD_RE = re.compile(r'(?<![\w.-])([A-N]\d{1,2})(?![\w-])')
def _codigo_b12(s, m):
    """B12 é também a vitamina, citada o tempo todo: só vira link quando aparece como código de argumento,
    seguido do título entre aspas, depois de "que é"/"which is" ou ao lado de outro código ("B10, B12", "E12 e B12")."""
    antes, depois = s[max(0, m.start() - 14):m.start()], s[m.end():m.end() + 14]
    return (depois[:2] in (' "', ' “', ' ‘') or re.search(r'(que é|which is) $', antes) is not None
            or re.search(r'[A-N]\d{1,2}(, | e | and )$', antes) is not None or re.match(r'(, | e | and )[A-N]\d{1,2}(?!\d)', depois) is not None)

def sem_marca(s):
    """Tira o marcador [[texto|caminho]], deixando só o texto (para cópia e compartilhamento)."""
    return re.sub(r'\[\[([^|\]]+)\|[^\]]+\]\]', r'\1', s)

def liga_pag(s, pre='../'):
    """[[texto|caminho]] vira um link para outra página do site (caminho a partir da raiz)."""
    return re.sub(r'\[\[([^|\]]+)\|([^\]]+)\]\]', lambda m: f'<a href="{pre}{m[2]}">{m[1]}</a>', s)

def liga(s, ctx):
    def f(m):
        c = UNIDOS[m[1]][0] if m[1] in UNIDOS else m[1]
        if c not in ARGS or c == ctx.get('c') or c in ctx.get('fora', ()): return m[0]
        if c == 'B12' and not _codigo_b12(s, m): return m[0]
        return f'<a class="ref" href="{ctx["pre"]}argumentos/{c.lower()}.html">{c}</a>'
    return COD_RE.sub(f, s)

def runs(el, ctx, em_link=False):
    out = e(limpa(el.text)) if el.text else ''
    if el.text and not em_link and el.tag != 'codeBlock': out = liga(out, ctx)
    for f in el:
        if f.tag == 'link':
            href = f.get('href', '')
            miolo = runs(f, ctx, True)
            out += miolo if href.startswith('#') else f'<a href="{e(href)}" {EXT}>{miolo}</a>'
        else:
            miolo = runs(f, ctx, em_link)
            tag = {'bold': 'strong', 'italic': 'em'}.get(f.tag)
            out += f'<{tag}>{miolo}</{tag}>' if tag else miolo
        if f.tail:
            t = e(limpa(f.tail))
            out += t if em_link else liga(t, ctx)
    return out

def junta_links(h):
    """Âncoras vizinhas para o mesmo destino viram uma só."""
    while True:
        n = re.sub(r'(<a href="([^"]+)"[^>]*>)((?:(?!</a>).)*)</a><a href="\2"[^>]*>', r'\1\3', h)
        if n == h: return h
        h = n

SEM_AUTOR = re.compile(r"^(<a [^>]+>)?(?!Corte|Brasil|Alemanha|ONU|Reino|Nonhuman|Te Awa|<em>)((?:[^<(]|<em>[^<]*</em>)*?\((?:c\. )?\d{4}[a-z]?\)\.\s*)")
PESSOA = re.compile(r"^(<a [^>]+>)?(?:[A-ZÀ-Ú][\w'À-ú-]+, [A-Z]\.(?: ?[A-Z]\.)* |(?:Aristóteles|Platão|Descartes|Tomás de Aquino|Agostinho|Kant|Bentham|Plutarco|Porfírio)\. )")
def sem_autor(h):
    """Listas de fontes mostram só o título da obra."""
    h = SEM_AUTOR.sub(lambda m: m[1] or '', h, 1)
    h = PESSOA.sub(lambda m: m[1] or '', h, 1)
    h = h.replace('&amp;', '\0')
    h = re.sub(r';\s*(?:[^;<]*?)\(\d{4}\)\.\s*', '; ', h)
    return h.replace('\0', '&amp;')

def tabela(t, ctx):
    ls = t.findall('row'); o = ['<div class="tabela"><table>']
    for i, r in enumerate(ls):
        tag = 'th' if r.find('cell').get('header') == 'true' else 'td'
        cels = ''.join(f'<{tag}{" scope=col" if tag == "th" else ""}>{junta_links("".join(runs(x, ctx) for x in c.findall("paragraph")))}</{tag}>' for c in r.findall('cell'))
        o.append(f'<tr>{cels}</tr>')
    return ''.join(o) + '</table></div>'

def lista(l, ctx, refs=False):
    tag = 'ol' if l.get('kind') == 'ordered' else 'ul'
    itens = []
    for li in l.findall('listItem'):
        h = junta_links(''.join(runs(p, ctx) for p in li.findall('paragraph')))
        itens.append(f'<li>{sem_autor(h) if refs else h}</li>')
    return f'<{tag}>' + ''.join(itens) + f'</{tag}>'

ARVORE = {
    'A15': '''<div class="arvore"><p class="q">Racional em qual sentido?</p><ul><li><span class="r">Forte: raciocínio abstrato</span>P2 fica verdadeira, <span class="f">mas P1 exclui bebês e pessoas com deficiência intelectual profunda</span></li><li><span class="r">Fraco: aprender, inferir, resolver problemas</span>P1 passa a incluir esses humanos, <span class="f">mas P2 fica falsa para muitos animais</span></li></ul></div>''',
    'A8': '''<div class="arvore"><p class="q">Existe uma característica C?</p><ul><li><span class="r">Não, é só a espécie</span><span class="f">Especismo nu: preconceito sem critério</span></li><li><span class="r">Sim, C é um traço específico</span>Todo humano tem C?<ul><li><span class="r">Não</span><span class="f">Sobreposição de espécies: exclui humanos protegidos</span></li><li><span class="r">Sim</span>C é relevante para dor e morte?<ul><li><span class="r">Não</span><span class="f">Critério irrelevante, como saber álgebra</span></li><li><span class="r">Sim</span><span class="f">Então o critério é a senciência, que os animais têm</span></li></ul></li></ul></li></ul></div>''',
}

CAPS = {}
md2xml.todos()
for arq in glob.glob(os.path.join(ROOT, 'data', 'capitulos', '*.xml')):
    c = os.path.basename(arq)[:-4]
    CAPS[c] = ET.parse(arq).getroot()
assert set(CAPS) <= set(ARGS) | set(UNIDOS) and {f'A{i}' for i in range(1, 13)} <= set(CAPS)
CAPS_PT = CAPS
if EN:  # capítulos traduzidos (data/en/capitulos_md); os demais aparecem como verbete
    CAPS = {}
    md2xml.todos(os.path.join(ROOT, 'data', 'en'))
    for arq in glob.glob(os.path.join(ROOT, 'data', 'en', 'capitulos', '*.xml')):
        CAPS[os.path.basename(arq)[:-4]] = ET.parse(arq).getroot()

def celulas(t, ctx):
    """Linhas de uma tabela como listas de HTML, sem o cabeçalho."""
    rs = []
    for r in t.findall('row'):
        if r.find('cell').get('header') == 'true': continue
        rs.append([junta_links(''.join(runs(p, ctx) for p in c.findall('paragraph'))) for c in r.findall('cell')])
    return rs

def itens_lista(l, ctx):
    return [junta_links(''.join(runs(p, ctx) for p in li.findall('paragraph'))) for li in l.findall('listItem')]

def separa(h):
    """Divide '<strong>Título.</strong> resto' em (título, resto)."""
    m = re.match(r'\s*<strong>(.*?)</strong>\s*(.*)$', h, re.S)
    return (m[1], m[2]) if m else ('', h)

def acordeao(titulo, miolo, aberto=False):
    return f'<details class="dobra"{" open" if aberto else ""}><summary>{titulo}</summary><div>{miolo}</div></details>'

def baloes(rs):
    return '<div class="baloes">' + ''.join(f'<figure class="balao"><blockquote>{r[1]}</blockquote><figcaption>{r[0]}</figcaption></figure>' for r in rs) + '</div>'

def silogismo(itens):
    o = ''
    for h in itens:
        t, resto = separa(h)
        conc = t.startswith('C')
        o += f'<li class="{"conc" if conc else "prem"}"><b>{t.rstrip(".")}</b><span>{resto}</span></li>'
    return f'<ol class="silogismo">{o}</ol>'

_ESPELHO = {}
def espelho():
    """As conexões dos capítulos acrescentados (NOVOS) aparecem também, invertidas, nos capítulos a que apontam."""
    if not _ESPELHO:
        for n, *_ in NOVOS:
            if n not in ARGS: continue  # absorvido por outro argumento
            ja_en = EN and n in CAPS  # capítulo traduzido: o motivo já vem em inglês
            for t in secao_cap(n, 6, CAPS if ja_en else CAPS_PT):
                if t.tag != 'table': continue
                for r in t.findall('row')[1:]:
                    cels = [texto(x) for x in r.findall('cell')]
                    if len(cels) < 3: continue
                    volta = {'Vem antes': 'Vem depois', 'Vem depois': 'Vem antes', 'Comes before': 'Vem depois', 'Comes after': 'Vem antes'}.get(cels[0])
                    for x in codigos(cels[1]):
                        if volta and x in ARGS: _ESPELHO.setdefault(x, []).append([volta, n, e(en.motivo(cels[2]) if EN and not ja_en else cels[2])])
        _ESPELHO.setdefault('', [])
    return _ESPELHO

def rede(rs, c, ctx):
    """Conexões: o que vem antes, este argumento, o que vem depois."""
    rs = [[{'Comes before': 'Vem antes', 'Comes after': 'Vem depois'}.get(re.sub('<[^>]+>', '', r[0]), r[0])] + r[1:] for r in rs]
    ja = {x for r in rs for x in codigos(re.sub('<[^>]+>', '', r[1]))}
    rs = rs + [r for r in espelho().get(c, []) if r[1] not in ja]
    def nos(dir_):
        o = ''
        for r in rs:
            if r[0] != dir_: continue
            cods = [x for x in codigos(re.sub('<[^>]+>', '', r[1])) if x in ARGS]
            alvo = ''.join(f'<a class="no" style="--c:{FAMILIAS[x[0]]["cor"]}" href="{ARGS[x]["slug"]}.html"><b>{x}</b> {e(ARGS[x]["frase"])}</a>' for x in cods)
            o += f'<div class="elo">{alvo}<small>{r[2]}</small></div>'
        return o
    return f'<div class="rede"><div><p class="ti">Costuma vir antes</p>{nos("Vem antes")}</div><div class="centro"><span>{c}</span><small>este argumento</small></div><div><p class="ti">Costuma vir depois</p>{nos("Vem depois")}</div></div>'

def por_plano(rs):
    cols = {}
    for r in rs: cols.setdefault(re.sub('<[^>]+>', '', r[0]), []).append(r)
    expl = {'Lógico': 'A forma é válida?', 'Epistemológico': 'A evidência sustenta?', 'Moral': 'O critério é coerente?',
            'Logical': 'Is the form valid?', 'Epistemological': 'Does the evidence support it?'}
    if EN: expl['Moral'] = 'Is the criterion coherent?'
    return '<div class="planos">' + ''.join(f'<div class="plano p-{slug(p)}"><h3>{e(p)}</h3><p class="ti2">{expl.get(p, {"pre": "../"})}</p>' + ''.join(acordeao(r[1], r[2]) for r in ls) + '</div>' for p, ls in cols.items()) + '</div>'

def cartoes_vies(rs):
    return '<div class="grade-v">' + ''.join(f'<div class="cartao vies"><h3>{r[0]}</h3><p>{r[1]}</p><p class="ev">{r[2]}</p></div>' for r in rs) + '</div>'

def revelar(rs):
    return '<div class="revelar">' + ''.join(f'<details class="carta"><summary><small>Se valesse para…</small><b>{r[0]}</b><i>Toque para ver</i></summary><div><p>{r[1]}</p><p class="ev">{r[2]}</p></div></details>' for r in rs) + '</div>'

def capitulo(c):
    """Devolve (tese, notas, abas) de um capítulo, com cada bloco na sua forma visual."""
    raiz = CAPS[c]
    fora = set(re.findall(r'^(C\d)\.$', '\n'.join(texto(b) for b in raiz.iter('bold')), re.M))
    ctx = dict(c=c, pre='../', fora=fora)
    tese, notas, secoes, sec = '', [], {}, None
    for no in raiz:
        h = no.get('heading') if no.tag == 'paragraph' else None
        if h == '1': continue
        if h == '2':
            m = re.match(r'(\d+)\.', texto(no))
            sec = secoes.setdefault(int(m[1]) if m else 0, [])
            continue
        if sec is None:
            if no.tag == 'paragraph':
                t = texto(no)
                if t in ('Índice', 'Contents'): continue
                if t.startswith(('Tese:', 'Thesis:')):
                    tese = re.sub(r'<strong>(Tese|Thesis):</strong>', '', junta_links(runs(no, ctx))).strip()
                elif t.startswith(('Família:', 'Family:')):
                    m = re.sub(r'^<strong>(Família|Family):</strong>.*?<strong>(Parte|Part):</strong>\s*(DIR|IND)\s*(·\s*)?', '', junta_links(runs(no, ctx))).strip()
                    if m: notas.append(m)
                else:
                    notas.append(junta_links(runs(no, ctx)))
            continue
        sec.append(no)
    P = lambda no, cx=ctx: junta_links(runs(no, cx))
    # 1. formulação
    b1 = ''
    for no in secoes[1]:
        if no.tag == 'list': b1 += silogismo(itens_lista(no, ctx))
        elif no.tag == 'paragraph':
            t = texto(no)
            b1 += f'<div class="dita"><span>Como se diz</span><p>{separa(P(no))[1]}</p></div>' if t.startswith(('Versão cotidiana', 'Everyday version')) else f'<p>{P(no)}</p>'
    b2 = next((baloes(celulas(no, ctx)) for no in secoes[2] if no.tag == 'table'), '')
    b3 = ''.join(f'<p>{P(no)}</p>' for no in secoes[3] if no.tag == 'paragraph')
    curta, retorno = '', ''
    for no in secoes[4]:
        if texto(no).startswith(('Pergunta de retorno', 'Question to ask back')): retorno = separa(P(no))[1]
        else: curta += f'<p>{P(no)}</p>'
    # 5. resposta completa
    b5, atual = {}, None
    for no in secoes[5]:
        if no.tag == 'paragraph' and no.get('heading') == '3':
            atual = texto(no)[1]; b5[atual] = dict(t=texto(no), n=[])
        else: b5[atual]['n'].append(no)
    def bloco5(k):
        o = ''
        for no in b5[k]['n']:
            if no.tag == 'paragraph':
                h = P(no); ti, resto = separa(h)
                if k == 'b' and ti: o += acordeao(ti, f'<p>{resto}</p>', not o)
                else: o += f'<p>{h}</p>'
            elif no.tag == 'list':
                its = itens_lista(no, ctx)
                if k == 'e' and all(separa(i)[0] for i in its): o += ''.join(acordeao(separa(i)[0], f'<p>{separa(i)[1]}</p>') for i in its)
                else: o += lista(no, ctx)
            elif no.tag == 'table': o += tabela(no, ctx)
            elif no.tag == 'codeBlock': o += (en.ARVORE if EN else ARVORE)[c]
        return o
    rot = {'a': 'Diagnóstico', 'b': 'Onde quebra', 'c': 'Dados e fontes', 'd': 'A melhor tréplica', 'e': 'Por que ela falha'}
    passos5 = ''.join(f'<li id="b5{k}"><span class="num">{k}</span><div><h3>{liga(e(re.sub(r"^\(.\)\s*", "", b5[k]["t"])), ctx)}</h3>{bloco5(k)}</div></li>' for k in b5)
    # 6 a 11
    t6 = next((no for no in secoes[6] if no.tag == 'table'), None)
    cx6 = dict(ctx, fora=set())
    b6 = ''.join(f'<p>{P(no, cx6)}</p>' for no in secoes[6] if no.tag == 'paragraph') + rede(celulas(t6, cx6), c, cx6)
    b7 = por_plano(celulas(next(no for no in secoes[7] if no.tag == 'table'), ctx))
    its8 = itens_lista(next(no for no in secoes[8] if no.tag == 'list'), ctx)
    b8 = '<div class="choques">' + ''.join(f'<div class="choque"><b>{separa(h)[0]}</b><p>{separa(h)[1]}</p></div>' for h in its8) + '</div>'
    b9 = cartoes_vies(celulas(next(no for no in secoes[9] if no.tag == 'table'), ctx))
    princ = next((texto(no) for no in secoes[10] if no.tag == 'paragraph'), '')
    b10 = f'<p class="principio">{e(limpa(princ))}</p>' + revelar(celulas(next(no for no in secoes[10] if no.tag == 'table'), ctx))
    ps11 = [P(no) for no in secoes[11] if no.tag == 'paragraph']
    b11 = f'<div class="balanca"><div class="acerta"><p class="ti">O que é verdade</p>{"".join(f"<p>{x}</p>" for x in ps11[:-1] or ps11)}</div>' + (f'<div class="mas"><p class="ti">Mas</p><p>{ps11[-1]}</p></div>' if len(ps11) > 1 else '') + '</div>'
    # referências
    refs = ''
    for no in secoes[0]:
        if no.tag == 'list': refs += lista(no, ctx, True)
        elif no.tag == 'paragraph':
            t = texto(no); h = P(no)
            if re.fullmatch(r'<strong>[^<]+</strong>', h): refs += f'<h3>{e(t)}</h3>'
            elif t: refs += f'<p>{h}</p>'
    abas = [
        ('responder', 'Responder', 'Para usar agora', f'<div class="duas"><section><h2 id="b4">Réplica</h2><div class="bloco curta" id="curta-txt">{curta}</div><p><button class="copiar" type="button" data-alvo="curta-txt">Copiar resposta</button></p></section><section><h2 id="b3">Para crianças</h2><div class="bloco crianca">{b3}</div></section></div>' + (f'<div class="retorno"><span>Devolva com uma pergunta</span><p>{retorno}</p></div>' if retorno else '')),
        ('argumento', 'O argumento', 'Formas e premissas', f'<h2 id="b2">Como pode aparecer</h2>{b2}<h2 id="b1">A versão mais forte</h2>{b1}'),
        ('desmontar', 'Desmontar', 'Passo a passo', f'<h2 id="b5">Resposta completa</h2><ol class="trilha5">{passos5}</ol>'),
        ('erros', 'Erros e vieses', 'O que faz parecer certo', f'<h2 id="b7">Erros de raciocínio</h2>{b7}<h2 id="b9">Vieses</h2>{b9}'),
        ('testar', 'Testar', 'Coerência e concessões', f'<h2 id="b10">Extrapolações</h2>{b10}<h2 id="b8">Contradições</h2>{b8}<h2 id="b11">O que o argumento acerta</h2>{b11}'),
        ('conexoes', 'Conexões', 'O que vem antes e depois', f'<h2 id="b6">Conexões</h2>{b6}{qe_bloco(c)}<h2 id="referencias">Referências</h2><div class="fontes">{refs}</div>'),
    ]
    return tese, notas, abas, curta

# ---------- página ----------
def desc_seo(d):
    d = re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', '', d))).strip()  # o texto pode chegar já escapado; page() escapa de novo
    if d and d[-1] not in '.!?…': d += '.'
    if d[:1].islower(): d = d[0].upper() + d[1:]  # as teses começam em minúscula depois de "Tese:"
    if len(d) < 70: d += ' Resposta com fontes, no guia para defensores dos animais.'
    if len(d) > 160: d = d[:157].rsplit(' ', 1)[0].rstrip(' ,;:') + '…'
    return d

LOGO = '<svg width="36" height="36" viewBox="0 0 40 40" aria-hidden="true"><path d="M6 2h28a4 4 0 0 1 4 4v22a4 4 0 0 1-4 4H19l-8 6v-6H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4z" fill="#0a3703"/><g fill="#ffeb5b"><ellipse cx="15.500" cy="11.500" rx="2.700" ry="6.800" transform="rotate(-10 15.500 11.500)"/><ellipse cx="24.500" cy="11.500" rx="2.700" ry="6.800" transform="rotate(10 24.500 11.500)"/><ellipse cx="20" cy="22" rx="8" ry="6.800"/></g><g fill="#0a3703"><circle cx="17" cy="21" r="1.100"/><circle cx="23" cy="21" r="1.100"/><circle cx="20" cy="24.200" r="1"/></g></svg>'
# Ícone "search" do Material Symbols (contorno, peso 400, 24px; Apache 2.0). A cor vem do CSS (.bbusca svg).
LUPA = '<svg class="lupa" width="20" height="20" viewBox="0 -960 960 960" aria-hidden="true" focusable="false"><path fill="currentColor" d="M784-120 532-372q-30 24-69 38t-83 14q-109 0-184.5-75.5T120-580q0-109 75.5-184.5T380-840q109 0 184.5 75.5T640-580q0 44-14 83t-38 69l252 252-56 56ZM380-400q75 0 127.5-52.5T560-580q0-75-52.5-127.5T380-760q-75 0-127.5 52.5T200-580q0 75 52.5 127.5T380-400Z"/></svg>'
# Licença dos textos e imagens originais do guia (não cobre material de terceiros citado ou linkado)
LICENCA = L('https://creativecommons.org/licenses/by/4.0/deed.pt-br', 'https://creativecommons.org/licenses/by/4.0/')
TODOS = 'index.html#argumentos'
# Menu principal: links diretos e dois grupos (Praticar e Aprofundar), que abrem como lista no computador e no celular.
MENU = [(TODOS, 'Argumentos'), ('objecoes-politicas.html', 'Objeções políticas'), ('argumentos-ruins.html', 'Pare de dizer isso'),
        ('Praticar', [('debate.html', 'Debate simulado'), ('treino.html', 'Treinar respostas')]),
        ('Aprofundar', [('raciocinio.html', 'O raciocínio antivegano'), ('mapa.html', 'Mapa de conexões'), ('familias.html', 'As 14 famílias'), ('exploracao.html', 'Tipos de exploração'),
                        ('falacias.html', 'Falácias'), ('vieses.html', 'Vieses'), ('alem-do-veganismo.html', 'Além do veganismo')]),
        ('glossario.html', 'Glossário'), ('biblioteca.html', 'Biblioteca'), ('sobre.html', L('Sobre', 'About'))]
def monta_menu(pre, atual):
    h = ''
    for u, t in MENU:
        if isinstance(t, list):
            t = [x for x in t if not (EN and x[0] in PT_ONLY)]
            dentro = any(x == atual for x, _ in t)
            itens = ''.join(f'<a href="{pre}{x}"{" aria-current=page" if x == atual else ""}>{e(n)}</a>' for x, n in t)
            h += f'<details class="sub"><summary{" class=aqui" if dentro else ""}>{e(u)}</summary><div class="sub-l">{itens}</div></details>'
        else:
            h += f'<a href="{pre}{u}"{" aria-current=page" if u == atual else ""}>{e(t)}</a>'
    return h

LANG = 'en' if EN else 'pt-BR'
def dados(path, title, desc, url, tipo, trilha, pergunta=None):
    org = {'@type': 'Organization', 'name': 'BiblioVerse', 'url': 'https://biblioverse.org', 'logo': SITE + '/assets/icon-512.png'}
    site = {'@type': 'WebSite', '@id': SITE + '/#site', 'name': NOME, 'url': SITE + '/', 'inLanguage': LANG, 'publisher': org, 'license': LICENCA}
    if path == 'index.html': grafo = [site]
    else:
        # dateModified: a mesma data da fonte usada no lastmod do sitemap; datePublished: a primeira publicação da página
        pg = {'@type': tipo, 'name': title, 'description': desc, 'url': url, 'inLanguage': LANG, 'isPartOf': {'@id': SITE + '/#site'}, 'dateModified': '@@DATAMOD@@'}
        if tipo == 'Article': pg.update(headline=title[:110], datePublished=PUBLICADO.get(path, HOJE), image=f'{SITE}/assets/share.png?v={VER_IMG}', author={'@type': 'Organization', 'name': NOME, 'url': SITE + '/sobre.html', 'logo': SITE + '/assets/icon-512.png'}, publisher=org, mainEntityOfPage=url, license=LICENCA)
        mig = [('Início', SITE + '/')] + [(n, f'{SITE}/{u.replace("index.html", "")}') for n, u in trilha] + [(title, url)]
        if pergunta:
            pg['mainEntity'] = {'@type': 'Question', 'name': html.unescape(pergunta[0]), 'acceptedAnswer': {'@type': 'Answer', 'text': html.unescape(pergunta[1])}}
        if path in ('sobre.html', 'about.html'):
            # O autor aparece nos dados estruturados só no Sobre, onde o nome dele já está no texto.
            pg['about'] = {'@id': SITE + '/#site'}
            pg['author'] = {'@id': SITE + '/#autor'}
            pg['relatedLink'] = [u for _, u, _ in PROJETOS_EN] if EN else [u for _, u, _ in PROJETOS_PT]
        grafo = [site, pg, {'@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': u} for i, (n, u) in enumerate(mig)]}]
    if path in ('sobre.html', 'about.html'):
        grafo.append({'@type': 'Person', '@id': SITE + '/#autor', 'name': 'Julio Cesar Prava', 'url': SITE + '/sobre.html#autor',
                      'jobTitle': L('Designer gráfico e ativista pelos animais', 'Graphic designer and animal advocate'),
                      'sameAs': ['https://www.instagram.com/sencientista/'],
                      'knowsAbout': L(['Ética animal', 'Veganismo', 'Sencientismo', 'Antiespecismo'], ['Animal ethics', 'Veganism', 'Sentientism', 'Antispeciesism'])})
        if not EN and os.path.exists(os.path.join(ROOT, LIVRO_PDF)):
            import livro_textos
            grafo.append({'@type': 'Book', '@id': SITE_PT + '/#livro', 'name': 'Guia de Argumentação Pelos Animais',
                          'alternativeHeadline': 'Respostas a mais de 290 argumentos contra o veganismo e o antiespecismo', 'isbn': livro_textos.ISBN.replace('-', ''),
                          'bookFormat': 'https://schema.org/EBook', 'inLanguage': 'pt-BR', 'author': {'@id': SITE + '/#autor'}, 'datePublished': '2026',
                          'url': f'{SITE_PT}/{LIVRO_PDF}', 'image': f'{SITE_PT}/livro/capa.webp', 'isAccessibleForFree': True, 'license': LICENCA})
    return '<script type="application/ld+json">' + json.dumps({'@context': 'https://schema.org', '@graph': grafo}, ensure_ascii=False).replace('</', '<\\/') + '</script>'

def chave(path):
    """Identificador neutro de uma página, igual nos dois idiomas: pasta + código (argumentos e argumentos ruins) ou o caminho em português."""
    m = re.match(r'(argumentos|ruins)/([^/]+)\.html$', path)
    if m: return m[1], (REV_ARG if m[1] == 'argumentos' else REV_RUIM).get(m[2], m[2])
    return '', path
def url_lingua(k, lg):
    pasta, x = k
    if pasta: x = f'{pasta}/{(SLUG_ARG_EN if pasta == "argumentos" else SLUG_RUIM_EN)[x] if lg == "en" else (SLUG_ARG_PT if pasta == "argumentos" else SLUG_RUIM_PT)[x]}.html'
    if lg == 'en': x = en.caminho(x)
    return (SITE_EN if lg == 'en' else SITE_PT) + '/' + ('' if x == 'index.html' else x)

SENC_PAG = 'alem/o-que-e-senciencia.html'
_SENC_RE = re.compile(r'\b(sentience|sentient)\b' if EN else r'\b(senciência|sencientes?)\b', re.I)
_SENC_FORA = {'a', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'summary', 'button', 'script', 'style', 'textarea', 'code', 'label', 'option', 'title', 'nav', 'svg'}

def liga_senciencia(corpo, path, pre):
    """A primeira menção a senciência no texto corrido da página leva à página que a define.
    Só no texto entre tags (nunca em atributos), fora de links, títulos e controles; não na própria página nem no glossário."""
    alvo = en.caminho(SENC_PAG) if EN else SENC_PAG
    if path in (alvo, '404.html') or path.startswith(('glossario', 'glossary')) or alvo in corpo: return corpo
    partes = re.split(r'(<[^>]+>)', corpo); fora = 0
    for i, p in enumerate(partes):
        if p.startswith('<'):
            m = re.match(r'<(/?)([a-zA-Z0-9]+)', p)
            if m and m[2].lower() in _SENC_FORA and not p.endswith('/>'): fora += -1 if m[1] else 1
            fora = max(fora, 0); continue
        if fora or not p.strip(): continue
        m = _SENC_RE.search(p)
        if m:
            partes[i] = p[:m.start()] + f'<a href="{pre}{alvo}">{m[0]}</a>' + p[m.end():]
            return ''.join(partes)
    return corpo

def page(path, title, desc, corpo, atual='', tipo='WebPage', trilha=(), pergunta=None, titulo_seo=None):
    """title: nome da página (JSON-LD, trilha); titulo_seo: o <title> e o og:title, quando diferentes do nome."""
    path = nova_url(path)
    k = chave(path)
    if EN: path = en.caminho(path)
    corpo = liga_senciencia(corpo, path, '../' * path.count('/'))
    PAGINAS.append(path)
    erro = path == '404.html'
    home = path == 'index.html'
    desc = desc_seo(desc)
    pre = '../' * path.count('/')
    url = SITE + '/' + ('' if home else path)
    u_pt, u_en = url_lingua(k, 'pt'), url_lingua(k, 'en')
    outra = u_pt if EN else u_en
    ALTERNA[path] = (u_pt, u_en)
    alterna = '' if not BILINGUE or path in PT_ONLY else f'<link rel="alternate" hreflang="pt-BR" href="{u_pt}"/>\n<link rel="alternate" hreflang="en" href="{u_en}"/>\n<link rel="alternate" hreflang="x-default" href="{u_pt}"/>\n'
    # o título da página inicial diz o que as pessoas buscam, e não só o nome
    full = L(f'Guia de Argumentação Pelos Animais: respostas a {MAIS_PT} objeções ao veganismo', f'For the Animals: answers to {MAIS_EN} objections to veganism') if home else f'{titulo_seo or title} | {NOME}'
    if len(full) > 60 and not home: full = titulo_seo or title  # o nome do site só entra quando cabe
    indexa = '<meta name="robots" content="noindex"/>\n' if erro else f'<link rel="canonical" href="{url}"/>\n' + alterna + dados(path, title, desc, url, tipo, trilha, pergunta) + '\n'
    base = '<base href="/"/>\n' if erro else ''
    menu = monta_menu(pre, atual)
    l = lambda u, t: f'<li><a href="{pre}{u}">{e(t)}</a></li>'
    idioma = '' if erro or not BILINGUE or path in PT_ONLY else f'<a class="idioma" href="{outra}" hreflang="{"pt-BR" if EN else "en"}" lang="{"pt-BR" if EN else "en"}" title="{"Ler em português" if EN else "Read in English"}">{"PT" if EN else "EN"}</a>' + chr(10)
    doc = f'''<!doctype html>
<html lang="{"en" if EN else "pt-BR"}">
<head>
<meta charset="utf-8"/>
{base}<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{e(full)}</title>
<meta name="description" content="{e(desc)}"/>
{indexa}<meta property="og:type" content="{'article' if tipo == 'Article' else 'website'}"/>
<meta property="og:site_name" content="{NOME}"/>
<meta property="og:title" content="{e(full)}"/>
<meta property="og:description" content="{e(desc)}"/>
<meta property="og:url" content="{url}"/>
<meta property="og:locale" content="{"en_US" if EN else "pt_BR"}"/>
<meta property="og:image" content="{SITE}/assets/share.png?v={VER_IMG}"/>
<meta property="og:image:width" content="1200"/>
<meta property="og:image:height" content="630"/>
<meta property="og:image:alt" content="{e(NOME)}: {"every objection deserves to be taken seriously." if EN else "toda objeção merece ser levada a sério."}"/>
<meta name="twitter:card" content="summary_large_image"/>
<meta name="twitter:image" content="{SITE}/assets/share.png?v={VER_IMG}"/>
<meta name="theme-color" content="#0a3703"/>
<link rel="license" href="https://creativecommons.org/licenses/by/4.0/"/>
<link rel="icon" href="{pre}assets/icon.svg" type="image/svg+xml"/>
<link rel="apple-touch-icon" href="{pre}assets/apple-touch-icon.png"/>
<link rel="manifest" href="{pre}manifest.webmanifest"/>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Mozilla+Headline:wght@500;600;700;800&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;700&family=Fraunces:opsz,wght@9..144,700&display=swap"/>
<link rel="stylesheet" href="{pre}assets/style.css?v={VER_CSS}"/>
<script>try{{if(!localStorage.getItem("gv-visto")){{document.documentElement.classList.add("chegada");localStorage.setItem("gv-visto","1")}}}}catch(e){{}}</script>
<script src="https://biblioverse.org/superbar.js" async></script>
</head>
<body data-base="{pre}">
<nav id="bvbar" class="bvbar" data-current="{"fortheanimals" if EN else "pelosanimais"}" data-offset="none" aria-label="BiblioVerse" style="position:relative;height:36px;background:linear-gradient(90deg,#4f7cff,#7a5cff)"><a href="https://biblioverse.org" style="color:#fff;line-height:36px;padding:0 14px;font-weight:700;text-decoration:none">BiblioVerse</a></nav>
<a class="skip" href="#main">Pular para o conteúdo</a>
<header class="topo"><div class="wrap topo-in">
<a class="marca" href="{pre}index.html">{LOGO}<span>{en.MARCA if EN else "Guia de Argumentação<br/>Pelos Animais"}</span></a>
<nav class="menu" aria-label="Principal">{menu}</nav>
<button class="bbusca" type="button" aria-label="Buscar um argumento">{LUPA}<span> Buscar</span> <kbd>Ctrl K</kbd></button>
{idioma}<button class="hamb" type="button" aria-label="Abrir menu" aria-expanded="false">☰</button>
</div></header>
<div id="busca" hidden><div class="bcx" role="dialog" aria-modal="true" aria-label="Buscar um argumento"><input id="q" type="search" aria-label="Buscar um argumento" placeholder="Digite a frase que você ouviu" autocomplete="off"/><div class="res" id="res"></div><p class="so-leitor" id="res-n" role="status"></p></div></div>
<main id="main">{corpo}</main>
<footer class="rodape"><div class="wrap rodape-in">
<div><strong>{NOME}</strong><p>Os argumentos usados para justificar a exploração animal, na sua versão mais forte, com o que acertam e onde falham.</p><p>Parte da <a href="https://biblioverse.org">BiblioVerse</a>.</p>{L(f'<p class="licenca">Textos e imagens originais sob licença <a rel="license noopener" href="{LICENCA}" target="_blank">CC BY 4.0</a>: compartilhe e adapte, citando a fonte. Material de terceiros citado ou linkado segue a licença de origem.</p>', f'<p class="licenca">Original texts and images licensed under <a rel="license noopener" href="{LICENCA}" target="_blank">CC BY 4.0</a>: share and adapt with attribution. Third-party material quoted or linked keeps its own license.</p>')}</div>
<div><p class="ti">Argumentos</p><ul>{l('comece-aqui.html', 'Como usar o guia')}{l(TODOS, 'Todos os argumentos')}{l('treino.html', 'Treinar respostas')}{l('debate.html', 'Debate simulado')}{l('familias.html', 'As 14 famílias')}{l('exploracao.html', 'Tipos de exploração')}{l('argumentos-ruins.html', 'Argumentos ruins de veganos')}{l('raciocinio.html', 'O raciocínio antivegano')}{l('mapa.html', 'Mapa de conexões')}</ul></div>
<div><p class="ti">Aprofundar</p><ul>{l('alem-do-veganismo.html', 'Além do veganismo')}{l('objecoes-politicas.html', 'Objeções políticas e éticas')}{l('biblioteca.html', 'Biblioteca')}{l('glossario.html', 'Glossário')}{l('falacias.html', 'Falácias')}{l('vieses.html', 'Vieses')}{l('sobre.html', 'Sobre o guia')}{l('sobre.html#privacidade', L('Privacidade', 'Privacy'))}</ul></div>
</div></footer>
<script src="{pre}assets/app.js?v={VER_JS}" defer></script>
<script src="{pre}assets/trecho.js?v={VER_TR}" defer></script>
{CF_BEACON}
</body></html>
'''
    doc = en.traduz_html(doc, nova_url) if EN else nova_url(doc)  # em inglês, a tabela de interface vem antes de converter os links
    doc = doc.replace('href="index.html"', 'href="./"').replace('href="../index.html"', 'href="../"')
    if not erro:  # lastmod pelo conteúdo principal (sem cabeçalho, menu e rodapé; versões de arquivos fora do hash)
        miolo = re.sub(r'\?v=[0-9a-f]{6,}', '', re.search(r'<main id="main">(.*)</main>', doc, re.S)[1])
        hs = _h.sha1(miolo.encode('utf-8')).hexdigest()[:16]
        ant_ = _LM_LG.get(path)
        _LM_NOVO[path] = ant_ if ant_ and ant_['h'] == hs else {'h': hs, 'd': HOJE}
        # a alteração nunca é anterior à publicação (vale para capítulos escritos antes e publicados depois)
        LASTMOD[path] = max(_LM_NOVO[path]['d'], PUBLICADO.get(path, ''))
        doc = doc.replace('@@DATAMOD@@', LASTMOD[path])
    alvo = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(alvo), exist_ok=True)
    open(alvo, 'w', encoding='utf-8', newline='\n').write(doc)
    if not erro: INDICE[path] = indexa_pagina(doc, path)

# Busca no conteúdo: de cada página saem o título, a descrição e as palavras do texto principal (já traduzidas, no site em inglês).
# Páginas que só reúnem as outras (início, mapa, raciocínio, treino, debate) ficam fora do conteúdo para não aparecerem em toda busca.
INDICE = {}
SEM_CONTEUDO = {'index.html', 'mapa.html', 'raciocinio.html', 'treino.html', 'debate.html', 'map.html', 'reasoning.html', 'practice.html'}
def normaliza(s):
    import unicodedata
    return unicodedata.normalize('NFD', s.lower()).encode('ascii', 'ignore').decode()
def indexa_pagina(doc, path):
    ti = re.search(r'<title>(.*?)</title>', doc, re.S)
    de = re.search(r'<meta name="description" content="([^"]*)"', doc)
    titulo = html.unescape(ti[1]).split(' | ')[0] if ti else path
    pal = ''
    if path not in SEM_CONTEUDO:
        m = re.search(r'<main id="main">(.*)</main>', doc, re.S)
        corpo = re.sub(r'<(script|style)\b.*?</\1>', ' ', m[1] if m else '', flags=re.S)
        texto = normaliza(html.unescape(re.sub(r'<[^>]+>', ' ', corpo)))
        pal = ' '.join(sorted(set(re.findall(r'[a-z0-9]{3,}', texto))))  # cada palavra uma vez: o índice fica pequeno e a busca por trecho de palavra continua funcionando
    return dict(t=titulo, d=html.unescape(de[1]) if de else '', c=pal)

def cabeca(trilha, titulo, lede='', extra=''):
    return f'<section class="cabeca"><div class="wrap"><p class="trilha">{trilha}</p><h1>{titulo}</h1>' + (f'<p class="lede">{lede}</p>' if lede else '') + extra + '</div></section>'
def lig(c, pre=''): return f'<a href="{pre}argumentos/{c.lower()}.html">{c}</a>'
def status(c): return '<span class="selo ok">Capítulo completo</span>' if c in CAPS else '<span class="selo">Verbete</span>'
def cartao(a, pre=''):
    f = FAMILIAS[a['fam']]
    return f'<a class="cartao" style="--c:{f["cor"]}" data-parte="{a["parte"]}" data-fam="{a["fam"]}" data-st="{"cap" if a["c"] in CAPS else "ver"}" href="{pre}argumentos/{a["slug"]}.html"><span class="cod">{a["c"]}</span><h3>{e(a["frase"])}</h3><p class="falha">{e(a["falha"])}</p>{status(a["c"])}</a>'
def pontos(f, pre=''):
    bol = ''.join(f'<i{" class=ok" if a["c"] in CAPS else ""}></i>' for a in f['args'])
    return f'<a class="linha-f" style="--c:{f["cor"]}" href="{pre}familias/{f["c"].lower()}.html" aria-label="{e(f["nome"])}: {f["n"]} {L("argumentos", "arguments")}" title="{e(f["nome"])}"><span>{f["c"]}</span><span class="pontos">{bol}</span></a>'
def elos(cods, fim=None, pre='', atual=None):
    h = ''.join(f'<li{" class=aqui" if c == atual else ""}><a href="{pre}argumentos/{c.lower()}.html" title="{e(ARGS[c]["frase"])}">{c}</a></li>' for c in cods)
    return f'<ol class="elos">{h}{fim or ""}</ol>'

# ---------- páginas ----------
PORCO = '<svg class="tinta porco" viewBox="0 0 220 220" aria-hidden="true"><circle cx="110" cy="122" r="92" fill="#ffeb5b" stroke="none"/><path d="M58 92c-16-22-26-40-22-52 16 2 36 14 50 30M162 92c16-22 26-40 22-52-16 2-36 14-50 30" fill="#fcfaf5"/><path d="M52 128c-3-40 26-66 58-66s62 26 59 66c-3 36-27 62-59 62s-55-26-58-62z" fill="#fcfaf5"/><path d="M80 142c0-13 13-21 30-21s30 8 30 21-13 21-30 21-30-8-30-21z" fill="#d6ecfb"/><path d="M99 137c0 5-1 9-2 11M122 137c0 5 1 9 2 11"/><path d="M74 104c5 5 12 5 17 0M129 104c5 5 12 5 17 0"/><path d="M96 174c9 5 19 5 28 0"/></svg>'
GALINHA = '<svg class="tinta galinha" viewBox="0 0 220 220" aria-hidden="true"><path d="M86 62c-8-14-2-28 8-26 2-10 18-12 22 0 10-4 20 8 12 24" fill="#d9602a"/><path d="M62 190c-14-34-10-74 8-100 18-26 62-30 82-4 22 28 24 72 8 104" fill="#fcfaf5"/><path d="M60 118c-22 6-40 2-48-8 2 20 18 38 44 40" fill="#d6ecfb"/><path d="M150 96l34 8-30 14" fill="#ffeb5b"/><path d="M152 122c6 10 4 22-4 26-6-8-8-18-6-26" fill="#d9602a"/><path d="M122 92c5-5 11-5 16 0"/><path d="M84 138c10 12 28 14 42 6M78 158c12 10 32 12 48 4"/></svg>'

def item_arg(a):
    f = FAMILIAS[a['fam']]
    ok = a['c'] in CAPS
    formas = ''.join(f'<li>"{e(x)}"</li>' for x in a['formas'])
    bot = 'Abrir o capítulo completo' if ok else 'Abrir o verbete'
    return f'<details class="item" style="--c:{f["cor"]}" data-parte="{a["parte"]}" data-fam="{a["fam"]}" data-st="{"cap" if ok else "ver"}" data-u="argumentos/{a["slug"]}.html"><summary><span class="cod">{a["c"]}</span><b>{e(a["frase"])}</b></summary><div class="abre"><p class="falha-i"><strong>Falha principal:</strong> {e(a["falha"])}</p><ul class="formas">{formas}</ul><a class="btn peq" href="argumentos/{a["slug"]}.html">{bot} →</a></div></details>'

def circulo(pre=''):
    aneis = [(250, 'Extraterrestres', 'alem/extraterrestres.html', '#e6f4fd', True), (205, 'IA e robôs', 'alem/ia-e-robos.html', '#bfe0f7', True), (160, 'Animais selvagens', 'alem/animais-selvagens.html', '#d8eebd', False), (115, 'Animais explorados', 'argumentos/a8.html', '#ffeb5b', False)]
    o = ''
    for r, t, u, cor, poss in aneis:
        o += f'<a href="{pre}{u}" class="anel"><circle cx="260" cy="260" r="{r}" fill="{cor}" stroke="#0a3703" stroke-width="2"{" stroke-dasharray=\"8 7\"" if poss else ""}/><text x="260" y="{260 - r + (21 if poss else 27)}" text-anchor="middle" fill="#0a3703">{t}{f"<tspan x=\"260\" dy=\"15\" class=\"poss\">possibilidade</tspan>" if poss else ""}</text></a>'
    return f'<svg class="circulo" viewBox="0 0 520 520" role="group" aria-label="Círculo moral em expansão: humanos, animais explorados, animais selvagens e, como possibilidades, IA e extraterrestres">{o}<circle cx="260" cy="260" r="62" fill="#0a3703"/><text x="260" y="266" text-anchor="middle" fill="#fff">Humanos</text></svg>'

def ramo(f):
    return f'<a class="ramo" style="--c:{f["cor"]}" href="#fam-{f["c"].lower()}"><span class="letra">{f["c"]}</span><b>{e(f["nome"])}</b><small>{e(f["perg"])}</small></a>'

# Os argumentos mais ouvidos no dia a dia (seleção editorial, guiada pelos "4Ns" de Piazza e colegas, 2015).
COMUNS = ['A4', 'G2', 'C1', 'J6', 'C2', 'F1', 'C5', 'H2', 'D1', 'E1', 'B1', 'K1']

def inicio():
    dir_, ind = [f for f in FAMILIAS.values() if f['parte'] == 'DIR'], [f for f in FAMILIAS.values() if f['parte'] == 'IND']
    chips = lambda g, ops: ''.join(f'<button class="chip" type="button" data-g="{g}" data-v="{v}" aria-pressed="{"true" if not v else "false"}">{e(t)}</button>' for v, t in ops)
    folhas = ''.join(f'<section class="grupo-f" id="fam-{f["c"].lower()}" style="--c:{f["cor"]}"><a class="aba-f" href="#fam-{f["c"].lower()}" aria-hidden="true" tabindex="-1">{f["c"]}</a><div class="folha"><h3><span class="letra">{f["c"]}</span><a href="familias/{f["c"].lower()}.html">{e(f["nome"])}</a> <small>{e(f["perg"])}</small></h3><div class="itens">{"".join(item_arg(a) for a in f["args"])}</div></div></section>' for f in FAMILIAS.values())
    guias = ''.join(f'<a href="#fam-{f["c"].lower()}" style="--c:{f["cor"]}" title="{e(f["nome"])}">{f["c"]}</a>' for f in FAMILIAS.values())
    exemplos = [ARGS[c] for c in ('A4', 'G2', 'C5', 'J6', 'H1', 'A8', 'L11', 'F1', 'B1', 'D3', 'E1', 'K1')]
    ex_json = json.dumps([dict(c=a['c'], f=a['frase'], r=a['falha'], u=f'argumentos/{a["slug"]}.html') for a in exemplos], ensure_ascii=False).replace('</', '<\\/')
    ini = exemplos[0]
    comuns = ''.join(f'<a class="comum" style="--c:{FAMILIAS[ARGS[c]["fam"]]["cor"]}" href="argumentos/{c.lower()}.html"><span class="cod">{c}</span><b>{e(ARGS[c]["frase"])}</b></a>' for c in COMUNS)
    ruins = ''.join(f'<details class="riscado"><summary><span>"{e(r["frase"])}"</span><i>{e(TIPOS[r["tipo"]][0])}</i></summary><div><p class="diga"><b>Diga:</b> {e(r["lugar"])}</p><a href="ruins/{r["c"].lower()}.html">Por que esse argumento é ruim →</a></div></details>' for r in RUINS)
    alemc = ''.join(cartao_alem(p) for p in alem.PAGINAS)
    tons = list(CORES.values())
    polc = ''.join(f'<a class="cartao pol-c" style="--c:{tons[i % len(tons)]}" href="politicas/{t["s"]}.html"><span class="cod">{e(t["t"])}</span><h3>"{e(t["frase"])}"</h3></a>' for i, t in enumerate(politicas.TEORIAS))
    corpo = f'''<section class="capa"><div class="wrap capa-in"><p class="etiqueta"><span>Para pensar com cuidado sobre os argumentos contra o veganismo:</span></p><h1>Até que ponto as objeções <mark>se sustentam</mark>?</h1><p class="lede">{e(DESCRICAO)}</p>
<div class="busca-h"><label class="so-leitor" for="hq">O que te disseram?</label><input id="hq" type="search" placeholder="O que te disseram? Ex.: de onde você tira proteína" autocomplete="off"/><div id="hres" class="hres" hidden></div></div>
<div class="comuns-w"><p class="comuns-t">Os mais ouvidos</p><div class="comuns">{comuns}</div></div>
<div class="cena-h">{PORCO}<div class="nota" id="nota"><p class="nota-ti">Alguém disse:</p><p class="nota-f"><s id="n-f">"{e(ini["frase"])}"</s></p><p class="nota-r" id="n-r">{e(ini["falha"])}</p><p class="nota-a"><a id="n-l" href="argumentos/{ini["slug"]}.html">Ver a resposta completa →</a><button id="n-o" type="button" class="btn peq alt">Outra objeção ↻</button></p></div>{GALINHA}</div>
<a class="rolar" href="#argumentos">{L(f"Role para ver mais de {MAIS_N} argumentos ↓", f"Scroll to see more than {MAIS_N} arguments ↓")}</a></div><script type="application/json" id="n-dados">{ex_json}</script></section>
<section class="bloco-cor lilas" id="argumentos"><div class="wrap"><div class="sec-cab centro-t"><h2>Todos os argumentos</h2><p>Um caderno com 14 divisórias. Toque em uma frase para ver a falha principal sem sair da página.</p></div>
<div class="barra-f"><div class="filtros"><input id="fq" type="search" placeholder="Filtrar: leão, churrasco, B12" aria-label="Filtrar argumentos"/>{chips('parte', [('', 'Todos'), ('DIR', 'Diretos'), ('IND', 'Indiretos')])}{chips('st', [('', 'Tudo'), ('cap', 'Capítulos completos')]) if len(set(CAPS) & set(ARGS)) < len(ARGS) else ''}<span id="contagem" aria-live="polite">{len(ARGS)} {L("argumentos", "arguments")}</span></div><nav class="guias" aria-label="Ir para a família">{guias}</nav></div>
<div class="caderno"><div id="catalogo">{folhas}</div></div></div></section>
<section class="bloco-cor azul" id="politicas"><div class="wrap"><div class="sec-cab centro-t"><h2>E se a pessoa parte de uma teoria política ou ética?</h2><p>Liberais, conservadores, marxistas, utilitaristas, feministas, religiosos, estoicos: cada teoria tem um princípio, e nenhuma oferece, nos próprios termos, uma razão para deixar os animais de fora.</p></div>
<div class="grade">{polc}</div><p class="centro-t" style="margin-top:22px"><a class="btn" href="objecoes-politicas.html">Ver todas as objeções políticas e éticas</a></p></div></section>
<section class="bloco-cor verde" id="grupos"><div class="wrap"><div class="sec-cab centro-t"><h2>Duas perguntas, catorze famílias</h2><p>Argumentos parecidos erram de modo parecido. Toda objeção tenta responder a uma destas duas perguntas.</p></div>
<div class="arvore-g"><div class="galho"><p class="pergunta"><small>Argumentos diretos</small>Os animais contam?</p><div class="ramos">{"".join(ramo(f) for f in dir_)}</div></div><div class="galho"><p class="pergunta"><small>Argumentos indiretos</small>É necessário, viável, eficaz?</p><div class="ramos">{"".join(ramo(f) for f in ind)}</div><p class="ressalva">Mesmo quando têm uma parte verdadeira, justificam no máximo exceções. Muitos ativistas evitam usá-los para defender os animais: outros movimentos sociais não defendem humanos com argumentos de saúde ou de ambiente. <a href="comece-aqui.html#indiretos">Entenda</a></p></div></div>
<div class="raizes-h"><p>Quase toda conversa termina em uma destas três raízes:</p><div>{"".join(f'<a href="argumentos/{c.lower()}.html"><b>{c}</b> {e(ARGS[c]["frase"])}</a>' for c in RAIZES)}</div><a class="mais" href="mapa.html">Ver o mapa de conexões →</a></div></div></section>
<section class="bloco-cor laranja" id="ruins"><div class="wrap"><div class="sec-cab centro-t"><h2>Pare de dizer isso, ou diga melhor</h2><p>A exigência vale para os dois lados. Estes argumentos circulam entre veganos e não resistem a exame como são ditos. Toque em um para ver como dizer melhor. Corrigir faz parte do processo, mas sem perder o foco: <a href="argumentos-ruins.html#corrigir-sem-perder-o-foco">por quê</a>.</p></div><div class="lista-riscada">{ruins}</div></div></section>
<section class="bloco-cor amarelo" id="alem"><div class="wrap alem-in"><div>{circulo()}</div><div><div class="sec-cab"><h2>Além do veganismo</h2><p>O critério da senciência não termina no prato. Clique em um círculo ou escolha um tema.</p></div><div class="lista-alem">{alemc}</div></div></div></section>
<section class="fecho"><div class="wrap"><h2>Pronto para a próxima conversa?</h2><p>Leia a objeção, pense no que diria e compare com a resposta.</p><a class="btn" href="debate.html">Simular um debate</a> <a class="btn alt" href="treino.html">Treinar respostas</a></div></section>'''
    page('index.html', NOME, L(f'Toda objeção merece ser levada a sério. Mais de {MAIS_N} argumentos contra o veganismo e o antiespecismo, na versão mais forte, com o que acertam e onde falham.', f'Every objection deserves to be taken seriously. More than {MAIS_N} arguments against veganism and antispeciesism, in their strongest form: what they get right and where they fail.'), corpo)

def cartao_ruim(r, pre=''):
    return f'<a class="cartao" style="--c:#b8460f" href="{pre}ruins/{r["c"].lower()}.html"><span class="cod">{r["c"]} · {e(TIPOS[r["tipo"]][0])}</span><h3>"{e(r["frase"])}"</h3><p class="falha">{e(texto_card_ruim(r))}</p></a>'

def texto_card_ruim(r, minimo=70):
    """Texto curto do card: o resumo escrito à mão ou o primeiro período de "por" (os dois primeiros, se o primeiro for curto demais).
    A explicação completa fica na página de cada item."""
    if r.get('resumo'): return r['resumo']
    fr = re.split(r'(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ"“])', r['por'][0].replace('*', ''))
    out, k = fr[0], 1
    while len(out) < minimo and k < len(fr): out += ' ' + fr[k]; k += 1
    return out

def cartao_alem(p, pre=''):
    return f'<a class="cartao" href="{pre}alem/{p["s"]}.html"><span class="selo{" ok" if p["selo"] != "Possibilidade" else ""}">{e(p["selo"])}</span><h3>{e(p["t"])}</h3><p>{e(p["res"])}</p></a>'

def lista_fontes(ls):
    return '<h2>Fontes e leituras</h2><div class="fontes"><ul>' + ''.join(f'<li><a href="{e(u)}" {EXT}>{e(t)}</a></li>' if u else f'<li>{e(t)}</li>' for t, u in ls) + '</ul></div>'

EQUILIBRIO = """<section class="equilibrio" id="corrigir-sem-perder-o-foco" aria-labelledby="eq-t"><h2 id="eq-t">Corrigir sem perder o foco</h2>
<p>Corrigir os próprios argumentos faz parte de qualquer movimento que leva a verdade a sério. Um argumento ruim dito por um vegano é desmontado na primeira conversa com alguém bem informado, e a derrota cai sobre a causa inteira. Por isso esta página existe.</p>
<p>Mas a correção tem um custo. O tempo e a energia de quem defende os animais são limitados, e cada hora gasta em brigas entre veganos é uma hora a menos para explicar o especismo, responder às objeções de quem ainda come animais e produzir conteúdo de qualidade. É uma troca: quando a briga interna toma o lugar do trabalho para fora, a estratégia provavelmente está errada. O projeto <a href="https://infighting.org" target="_blank" rel="noopener">End Infighting</a> reúne as causas e os custos dessas brigas em movimentos sociais.</p>
<h3>O limite não é bem definido</h3>
<p>Corrigir veganos e responder a exploradores de animais não são duas tarefas separadas. Abandonar um argumento ruim é também preparar a próxima conversa com quem não é vegano. Alguns exemplos:</p>
<ul>
<li><strong>Correção que vale a pena:</strong> parar de dizer que {RUIM:Gorilas, touros e cavalos}. O argumento cai na primeira réplica e troca uma questão ética por uma de biologia mal contada.</li>
<li><strong>Correção que protege pessoas:</strong> desmentir que {RUIM:Veganos não precisam suplementar B12}. Aqui o erro não só enfraquece o argumento, como põe em risco a saúde de quem acredita nele.</li>
<li><strong>Briga que provavelmente não vale:</strong> semanas de discussão pública contra um ativista por uma frase imprecisa, enquanto ninguém responde bem à pergunta "de onde vem a proteína?", que quase todo vegano já ouviu.</li>
<li><strong>Debate que pode se arrastar:</strong> a divergência sobre estratégias, como reformas de bem-estar ou abolição. É um debate legítimo, mas, se ocupa todo o espaço, os animais deixam de ser o centro da conversa.</li>
</ul>
<h3>Antes de expor, chamar para conversar</h3>
<p>Quando alguém do movimento erra, a primeira resposta pode ser uma conversa em particular, com boa-fé, e não uma exposição pública. É o que ativistas chamam de <em>calling in</em>, por oposição ao <em>calling out</em>, a crítica pública. Kelly Anthis, do Sentience Institute, descreve o <em>calling in</em> como tratar o erro em particular, com caridade e comunicação não violenta, para que a pessoa não fique na defensiva (<a href="https://www.sentienceinstitute.org/blog/dei">2018</a>). O projeto End Infighting acrescenta que humilhar alguém costuma deixá-lo mais defensivo, e não mais aberto, e que responsabilizar é explicar as consequências de um comportamento respeitando a dignidade de quem errou (<a href="https://infighting.org/tools-and-practices/honor-dignity-when-holding-people-accountable">Honor dignity</a>).</p>
<p>Isso não é acobertar. Se a conversa em particular não resolve, ou se o caso envolve abuso e há pessoas a proteger, pode ser preciso tornar o problema público ou levá-lo às instâncias adequadas. Anthis menciona outro cuidado: o <em>covering</em>, quando pessoas de grupos marginalizados escondem ou atenuam a própria identidade para serem aceitas. Um movimento em que as pessoas precisam se esconder perde gente e perspectivas, e líderes que podem se mostrar como são ajudam outros a sentir que pertencem. Veja os verbetes <a href="glossario.html#chamar-para-conversar-calling-in">chamar para conversar</a> e <a href="glossario.html#covering-atenuacao-de-identidade">covering</a>.</p>
<h3>Uma regra prática</h3>
<p>Antes de corrigir alguém, vale perguntar: <em>essa correção vai melhorar a próxima conversa com quem ainda não é vegano?</em> Se sim, corrija o argumento, e não a pessoa, de preferência em particular ou com uma alternativa melhor pronta. Depois, volte ao trabalho que importa: explicar por que os animais contam.</p>
</section>"""

def marca_ruins(txt, pre='../'):
    def f(m):
        r = next(x for x in RUINS if x.get('frase_pt', x['frase']).startswith(m[1]))  # marcadores usam a frase em português
        return f'<a href="{pre}ruins/{r["c"].lower()}.html">"{e(r["frase"].rstrip("."))}"</a>'
    return re.sub(r'\{RUIM:([^}]+)\}', f, txt)

def paginas_ruins():
    grupos = ''
    for k, (nome, desc) in TIPOS.items():
        grupos += f'<h2 style="margin:0 0 6px">{e(nome)}</h2><p style="margin:0 0 14px">{e(desc)}</p><div class="grade" style="margin-bottom:34px">{"".join(cartao_ruim(r) for r in RUINS if r["tipo"] == k)}</div>'
    corpo = cabeca('<a href="./">Início</a>', 'Argumentos ruins que veganos deveriam parar de usar, ou usar de forma melhor', 'Um argumento não fica bom porque defende a causa certa. O único que sobrevive ao escrutínio repetido é o que sempre foi verdadeiro: prejudicar seres sencientes sem necessidade é injusto.') + f'<section class="secao"><div class="wrap">{marca_ruins(EQUILIBRIO, "")}{grupos}<p>Este grupo vem do livro <em>Veganismo Baseado em Evidências</em>. O critério para julgar cada tática é o do melhor cenário: qual abordagem, avaliada com honestidade sobre suas consequências, reduz mais sofrimento.</p></div></section>'
    page('argumentos-ruins.html', 'Argumentos ruins de veganos: pare de usar ou use melhor', L('Argumentos usados por veganos que não resistem a exame, de saúde e fome a gatos e psicopatia, e como dizer melhor o que cada um tenta dizer.', "Arguments vegans use that don't survive scrutiny, from health and hunger to cats and psychopathy, and how to say better what each one is trying to say."), corpo, 'argumentos-ruins.html', 'CollectionPage')
    for i, r in enumerate(RUINS):
        nome, desc = TIPOS[r['tipo']]
        cods_ = list(dict.fromkeys(UNIDOS[x][0] if x in UNIDOS else x for x in r['liga']))
        lig_ = ''.join(cartao(ARGS[c], '../') for c in cods_)  # cada argumento ligado com a falha principal dele
        grupo_ = ''.join(f'<a class="no" style="--c:#b8460f" href="{SLUG_RUIM[x["c"].lower()]}.html"><b>{x["c"]}</b> {e(x["frase"])}</a>' for x in RUINS if x['tipo'] == r['tipo'] and x is not r)
        ant, prox = RUINS[i - 1] if i else None, RUINS[i + 1] if i + 1 < len(RUINS) else None
        lk = lambda x: liga_pag(liga(e(x), {'pre': '../'}))  # códigos (L21) e [[texto|página]] viram links
        pp = lambda x, t: f'<a href="{SLUG_RUIM[x["c"].lower()]}.html"><small>{t}</small>{x["c"]}. {e(x["frase"])}</a>'
        art = '<div class="troca"><div class="nao"><p class="ti">Por que é ruim</p>' + ''.join(f'<p>{lk(x)}</p>' for x in r['por']) + f'</div><div class="sim"><p class="ti">Como dizer melhor</p><p>{lk(r["lugar"])}</p>' + (f'<p class="ev">{lk(r["nota"])}</p>' if r.get('nota') else '') + (f'<p class="ev">{L("Também aparece como", "Also heard as")}: ' + ', '.join(f'“{e(x)}”' for x in r['formas']) + '.</p>' if r.get('formas') else '') + f'</div></div><h2>Veja também</h2><div class="grade">{lig_}</div>' + teorias_ligadas(cods_) + (lista_fontes(r['fontes']) if r.get('fontes') else '') + (f'<h2>{L("Outros argumentos deste grupo", "More from this group")}: {e(nome)}</h2><div class="nos">{grupo_}</div>' if grupo_ else '') + f'<nav class="pass" aria-label="Outros argumentos">' + (pp(ant, 'Anterior') if ant else '') + (pp(prox, 'Próximo') if prox else '') + '</nav>'
        ops = [['por', L('Por que é ruim', 'Why it is weak'), L('Por que é ruim', 'Why it is weak'), sem_marca(' '.join(r['por']))]]
        if len(r['por']) > 1: ops.append(['frase', L('Em uma frase', 'In one sentence'), L('Por que é ruim, em uma frase', 'Why it is weak, in one sentence'), r['por'][0]])
        cartao_ = dict(ops=ops, cab=L('Pare de dizer', 'Stop saying'), caixa=[L('Diga melhor', 'Say it better'), r['lugar']], inclui=L('Incluir “como dizer melhor”', 'Include “how to say it better”'), incluiResp=L('Incluir “por que é ruim”', 'Include “why it is weak”'),
                       dica=L('O argumento, por que é ruim e como dizer melhor numa imagem para as redes.', 'The argument, why it is weak and how to say it better in one image for social media.'))
        art += '<script type="application/json" id="resp-dados">' + json.dumps(cartao_, ensure_ascii=False).replace('</', '<\\/') + '</script>'
        pag = f'<section class="cena" style="--c:#b8460f"><div class="wrap"><p class="trilha"><a href="../">Início</a> / <a href="../argumentos-ruins.html">Argumentos ruins</a> / {e(nome)}</p><div class="fala"><span class="selo-c">{r["c"]}</span><h1>"{e(r["frase"])}"</h1></div><div class="tese-c"><span>{e(nome)}</span><p>{e(desc)}</p></div></div></section><div class="wrap paineis">{art}</div>'
        fr_ = r['frase'].rstrip('.')
        page(f'ruins/{r["c"].lower()}.html', fr_, L(f'Por que parar de dizer “{r["frase"].rstrip(".")}”, ou como dizer melhor: {r["por"][0]}', f'Why to stop saying “{r["frase"].rstrip(".")}”, or how to say it better: {r["por"][0]}'), pag, 'argumentos-ruins.html', 'Article', [('Argumentos ruins', 'argumentos-ruins.html')], (L(f'Por que parar de dizer "{r["frase"].rstrip(".")}"?', f'Why stop saying "{r["frase"].rstrip(".")}"?'), r['por'][0] + ' ' + L('Diga melhor: ', 'Say it better: ') + r['lugar']), titulo_ruim(fr_))

def paginas_alem():
    corpo = cabeca('<a href="./">Início</a>', 'Além do veganismo', 'O veganismo é uma parte do sencientismo, ao lado do antiespecismo, e não o limite dele.') + f'<section class="secao"><div class="wrap alem-in"><div>{circulo()}</div><h2 class="so-leitor">{L("Temas", "Topics")}</h2><div class="lista-alem">{"".join(cartao_alem(p) for p in alem.PAGINAS)}</div></div></section>'
    page('alem-do-veganismo.html', 'Além do veganismo', L('Antiespecismo, sencientismo, estado da arte da ética animal, sofrimento de animais selvagens e a possibilidade de senciência em IA e extraterrestres.', 'Antispeciesism, sentientism, the state of the art in animal ethics, wild animal suffering and the possibility of sentience in AI and extraterrestrials.'), corpo, 'alem-do-veganismo.html', 'CollectionPage')
    for i, p in enumerate(alem.PAGINAS):
        lado = ''.join(f'<a href="{x["s"]}.html"{" aria-current=page" if x is p else ""}>{e(x["t"])}</a>' for x in alem.PAGINAS)
        # {RUIM:começo da frase} vira um link para a página de "Pare de dizer isso", cujo código é renumerado no build
        def ruim(m):
            r = next(x for x in RUINS if x.get('frase_pt', x['frase']).startswith(m[1]))  # marcadores usam a frase em português
            return f'<a href="../ruins/{r["c"].lower()}.html">{r["c"]}, "{e(r["frase"].rstrip("."))}"</a>'
        texto_ = re.sub(r'\{RUIM:([^}]+)\}', ruim, p['corpo'])
        pag = cabeca(f'<a href="../">Início</a> / <a href="../alem-do-veganismo.html">Além do veganismo</a> / {e(p["selo"])}', e(p['t']), e(p['res'])) + f'<div class="wrap lay"><nav class="indice" aria-label="Além do veganismo"><p class="ti">Nesta seção</p><div class="lado">{lado}</div></nav><article class="artigo">{texto_}{lista_fontes(p["fontes"])}</article></div>'
        page(f'alem/{p["s"]}.html', p['t'], p['res'], pag, 'alem-do-veganismo.html', 'Article', [('Além do veganismo', 'alem-do-veganismo.html')])

def espectro():
    """Bloco "Da esquerda à direita" da página de objeções políticas: valores de cada lado que pedem considerar os animais."""
    E_ = politicas.ESPECTRO
    def tabela(lado, itens):
        linhas = ''.join(f'<tr><td><strong>{e(v)}</strong></td><td>{e(d)} <a href="politicas/{s_}.html">{L("Ver a teoria", "See the theory")} →</a></td></tr>' for v, d, s_ in itens)
        return f'<h3 style="margin:22px 0 10px">{e(lado)}</h3><div class="tabela"><table><tr><th scope="col">{L("Valor", "Value")}</th><th scope="col">{L("Por que leva a considerar os animais", "Why it leads to considering animals")}</th></tr>{linhas}</table></div>'
    return f'<div class="estreito" style="margin-top:40px"><h2>{e(E_["titulo"])}</h2><p>{e(E_["intro"])}</p>' + ''.join(tabela(l, i) for l, i in E_['lados']) + f'<p style="margin-top:18px">{e(E_["fecho"])}</p></div>'

def resumo_card(texto, limite=210):
    """Nos cards de Objeções políticas, princípios longos aparecem só com o primeiro período, para os cards terem tamanho parecido.
    O texto inteiro continua na página da teoria."""
    if len(texto) <= limite: return texto
    return re.split(r'(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])', texto, maxsplit=1)[0]

def paginas_politicas():
    """Objeções vindas de teorias éticas e políticas (dados em tools/politicas.py)."""
    tons = list(CORES.values())
    def nos(cods, pre='../'):
        return ''.join(f'<a class="no" style="--c:{FAMILIAS[c[0]]["cor"]}" href="{pre}argumentos/{c.lower()}.html"><b>{c}</b> {e(ARGS[c]["frase"])}</a>' for c in dict.fromkeys(UNIDOS[x][0] if x in UNIDOS else x for x in cods))
    cards = ''.join(f'<a class="cartao" style="--c:{tons[i % len(tons)]}" href="politicas/{t["s"]}.html"><span class="cod">{e(t["t"])}</span><h3>"{e(t["frase"])}"</h3><p class="falha">{e(resumo_card(t["principio"]))}</p></a>' for i, t in enumerate(politicas.TEORIAS))
    corpo = cabeca('<a href="./">Início</a>', 'Objeções políticas e éticas', 'O que cada teoria ética ou política costuma dizer para deixar os animais de fora, por que essa exclusão contradiz o próprio princípio da teoria e por que os animais devem ser incluídos.') + f'''<section class="secao"><div class="wrap">
<p class="estreito" style="margin:0 0 26px">{e(politicas.INTRO)}</p>
<h2 class="so-leitor">{L("As teorias", "The theories")}</h2><div class="grade">{cards}</div>
{espectro()}
</div></section>'''
    page('objecoes-politicas.html', 'Objeções políticas e éticas', L('Liberalismo, marxismo, anarquismo, utilitarismo, Rawls, Kant, feminismo, antirracismo e outras teorias: por que nenhuma oferece, nos próprios termos, razão para excluir os animais.', 'Liberalism, Marxism, anarchism, utilitarianism, Rawls, Kant, feminism, anti-racism and other theories: why none offers, on its own terms, a reason to exclude animals.'), corpo, 'objecoes-politicas.html', 'CollectionPage')
    T = politicas.TEORIAS
    for i, t in enumerate(T):
        cor = tons[i % len(tons)]
        ant, prox = T[i - 1] if i else None, T[i + 1] if i + 1 < len(T) else None
        pp = lambda x, r: f'<a href="{x["s"]}.html"><small>{r}</small>{e(x["t"])}</a>'
        art = (f'<h2>Réplica</h2><div class="bloco curta" id="curta-txt"><p>{e(t["curta"])}</p></div><p><button class="copiar" type="button" data-alvo="curta-txt">Copiar resposta</button></p>'
               f'<div class="retorno"><span>Devolva com uma pergunta</span><p>{e(t["pergunta"])}</p></div>'
               '<h2>Por que excluir os animais contradiz o princípio</h2><ul class="pol-q">' + ''.join(f'<li>{liga_pag(liga(e(x), {"pre": "../"}))}</li>' for x in t['quebra']) + '</ul>'
               f'<div class="troca"><div class="nao"><p class="ti">A melhor tréplica</p><p>{liga(e(t["replica"]), {"pre": "../"})}</p></div><div class="sim"><p class="ti">A resposta</p><p>{liga(e(t["resposta"]), {"pre": "../"})}</p></div></div>'
               + ''.join(f'<h2>{e(ti)}</h2>' + ''.join(f'<p>{liga_pag(liga(e(x), {"pre": "../"}))}</p>' for x in ps) for ti, ps in t.get('mais', []))
               + (f'<h2>{L("Quem defende os animais a partir desta teoria", "Who defends animals from within this theory")}</h2><p>{L("Autores, ativistas e grupos que partem desta teoria e mostram por que ela precisa incluir os animais e os demais seres sencientes.", "Authors, activists and groups who start from this theory and show why it has to include animals and other sentient beings.")}</p><ul class="pol-q">' + ''.join(f'<li><strong>{e(n)}:</strong> {e(d)}</li>' for n, d in t['nomes']) + '</ul>' if t.get('nomes') else '') +
               f'<h2>Veja também</h2><div class="nos">{nos(t["liga"])}</div>' + lista_fontes(t['fontes']) +
               '<nav class="pass" aria-label="Outras teorias">' + (pp(ant, 'Anterior') if ant else '') + (pp(prox, 'Próxima') if prox else '') + '</nav>')
        pag = (f'<section class="cena" style="--c:{cor}"><div class="wrap"><p class="trilha"><a href="../">Início</a> / <a href="../objecoes-politicas.html">Objeções políticas e éticas</a> / {e(t["t"])}</p>'
               f'<div class="fala"><h1>"{e(t["frase"])}"</h1></div><div class="tese-c"><span>{e(t["t"])}: o princípio</span><p>{e(t["principio"])}</p></div></div></section><div class="wrap paineis">{art}</div>')
        page(f'politicas/{t["s"]}.html', L(f'{t["t"]} e a questão animal', f'{t["t"]} and the animal question'), L(f'{t["t"]}: por que a objeção "{t["frase"]}" contradiz o princípio da própria teoria.', f'{t["t"]}: why the objection "{t["frase"]}" contradicts the theory\'s own principle.'), pag, 'objecoes-politicas.html', 'Article', [("Objeções políticas e éticas", "objecoes-politicas.html")], (t['frase'], t['resposta']))

def pagina_debate():
    """Debate simulado: dados em tools/debate.py, lógica em assets/debate.js. A conversa segue o grafo do raciocínio antivegano."""
    G = grafo()
    jogaveis = [c for c in ORDEM if c in debate.OP]
    faltam = [c for c in COMUNS if c not in debate.OP]
    assert not faltam, f'aberturas sem respostas no debate: {faltam}'
    n = {}
    for c in jogaveis:
        o = debate.OP[c]
        n[c] = dict(f=ARGS[c]['frase'], u=f'argumentos/{ARGS[c]["slug"]}.html', cor=FAMILIAS[ARGS[c]['fam']]['cor'],
                    o={t: [o[t], o[t + 'e']] for t in ('f', 'm', 'r')}, p=[[x, m] for x, m in G.get(c, {}).items() if x in debate.OP])
    # quem nenhuma conexão alcança também abre conversas, para que todo argumento jogável apareça
    chegam = {x for v in n.values() for x, _ in v['p']}
    aberturas = COMUNS + [c for c in jogaveis if c not in chegam and c not in COMUNS]
    js = json.dumps(dict(n=n, aberturas=aberturas, pessoas=debate.PESSOAS), ensure_ascii=False).replace('</', '<\\/')
    corpo = cabeca('<a href="./">Início</a>', 'Debate simulado', 'Alguém começa com um dos argumentos mais ouvidos. Você escolhe a resposta, e a conversa segue para onde esses debates costumam ir. No fim, veja como foi.') + f'''<section class="secao"><div class="wrap estreito">
<div id="debate" class="debate"><noscript><p>O debate simulado precisa de JavaScript. Sem ele, veja <a href="index.html#argumentos">todos os argumentos</a>, com as respostas.</p></noscript></div>
<p class="fino" style="margin-top:26px">Cada rodada tem uma resposta forte, uma fraca (exagerada, enviesada ou que troca a questão ética por outra) e uma ruim. As respostas fortes resumem os capítulos do guia; as fracas e as ruins vêm, em boa parte, dos <a href="argumentos-ruins.html">argumentos que veganos deveriam parar de usar</a>. {L(f"São {len(jogaveis)} argumentos jogáveis, ligados pelo", f"There are {len(jogaveis)} playable arguments, linked by the")} <a href="raciocinio.html">{L("raciocínio antivegano", "anti-vegan line of reasoning")}</a>.</p>
</div></section><script type="application/json" id="deb-dados">{js}</script><script src="assets/debate.js?v={VER_DEB}" defer></script>'''
    page('debate.html', 'Debate simulado', L('Jogo para treinar uma conversa com quem não é vegano: escolha a melhor resposta para cada argumento e veja como você se saiu no debate.', "A game to practice a conversation with someone who isn't vegan: pick the best answer to each argument and see how you did in the debate."), corpo, 'debate.html')

def treino():
    cartas = [dict(c=a['c'], f=a['frase'], r=a['falha'], u=f'argumentos/{a["slug"]}.html', p=a['parte'], cor=FAMILIAS[a['fam']]['cor'], fam=a['fam']) for a in ARGS.values()]
    cad = [dict(n=c['n'], cods=c['cods']) for c in CADEIAS]
    ops = ''.join(f'<option value="fam:{f["c"]}">{L("Família", "Family")} {f["c"]}: {e(f["nome"])}</option>' for f in FAMILIAS.values())
    opc = ''.join(f'<option value="cad:{i}">{L("Conversa", "Conversation")}: {e(c["n"])}</option>' for i, c in enumerate(CADEIAS))
    # Modo "Encontre a premissa oculta" (Nobis, Animals & Ethics 101, p. 11): a frase cotidiana do capítulo, o princípio que ela
    # deixa implícito (o mesmo que o bloco Extrapolações testa) e por que ele não se sustenta.
    prem = [dict(c=c, f=f, r=r, x=x, u=f'argumentos/{c.lower()}.html', cor=FAMILIAS[c[0]]['cor']) for c, f, r, x in (
        ('A8', L('É só uma galinha. Humano é humano, bicho é bicho.', "It's just a chicken. Humans are humans, animals are animals."),
         L('Pertencer a outra espécie basta para que os interesses de alguém deixem de contar.', "Belonging to another species is enough for someone's interests to stop counting."),
         L('Sem essa premissa, a frase só constata uma diferença de espécie; é ela que transforma a diferença em permissão.', 'Without this premise, the phrase only notes a difference in species; the premise is what turns the difference into permission.')),
        ('A21', L('Animal não tem deveres, não paga imposto, não respeita lei nenhuma. Então não pode ter direitos.', "Animals have no duties, don't pay taxes, don't obey any law. So they can't have rights."),
         L('Só tem direitos quem pode ter deveres.', 'Only those who can have duties have rights.'),
         L('Bebês e pessoas com deficiência cognitiva profunda também não têm deveres, e ninguém conclui que eles não têm direitos.', 'Babies and people with profound cognitive disabilities have no duties either, and nobody concludes that they have no rights.')),
        ('B2', L('Se o animal não sofreu, qual o problema? Ele nem sabe que vai morrer.', "If the animal didn't suffer, what's the problem? It doesn't even know it's going to die."),
         L('Uma morte sem dor não prejudica quem morre.', "A painless death doesn't harm the one who dies."),
         L('A morte tira de quem morre todo o futuro que teria; a ausência de dor não devolve esse futuro.', 'Death takes from the one who dies the whole future they would have had; the absence of pain does not give that future back.')),
        ('C1', L('Comer carne é natural. O ser humano sempre comeu, faz parte da nossa natureza.', "Eating meat is natural. Humans have always eaten it; it's part of our nature."),
         L('O que é natural é moralmente legítimo.', 'What is natural is morally legitimate.'),
         L('Muita coisa natural, como a agressão entre rivais, não é aceita por ser natural: "natural" descreve, não justifica.', 'Many natural things, such as aggression between rivals, are not accepted because they are natural: "natural" describes, it does not justify.')),
        ('C2', L('Olha os meus dentes. Temos caninos, somos onívoros. Fomos feitos para comer carne.', "Look at my teeth. We have canines; we're omnivores. We were made to eat meat."),
         L('Se o corpo consegue fazer algo, é legítimo fazer.', 'If the body can do something, it is legitimate to do it.'),
         L('Poder fazer não mostra que se deve fazer: o corpo também consegue ferir, e isso não autoriza ferir.', 'Being able to do something does not show that one should: the body can also hurt others, and that does not license hurting them.')),
        ('C5', L('Na natureza é assim. Vai pedir para o leão virar vegano?', "That's how nature works. Are you going to ask the lion to go vegan?"),
         L('O que outros animais fazem também é permitido para nós.', 'What other animals do is also allowed for us.'),
         L('O leão não tem escolha nem avalia o que faz; nós temos, e não tomamos os animais como modelo para outras condutas.', 'The lion has no choice and does not weigh what they do; we do, and we do not take animals as a model for other conduct.')),
        ('C9', L('Sobrevive o mais forte. É a lei da selva. Os fracos servem aos fortes.', 'Survival of the fittest. It\'s the law of the jungle. The weak serve the strong.'),
         L('Quem é mais forte tem o direito de usar quem é mais fraco.', 'Whoever is stronger has the right to use whoever is weaker.'),
         L('A mesma premissa autorizaria qualquer abuso contra pessoas mais fracas; a ética existe justamente para pôr limites à força.', 'The same premise would license any abuse of weaker people; ethics exists precisely to put limits on force.')),
        ('D1', L('Sempre comemos carne. Meus avós comiam, meus pais comiam, não é agora que vai mudar.', "We've always eaten meat. My grandparents ate it, my parents ate it; it's not going to change now."),
         L('O que sempre foi feito deve continuar.', 'What has always been done should continue.'),
         L('Muitas práticas antigas foram abandonadas quando se viu o dano que causavam: a idade de um costume não mostra que ele é certo.', 'Many old practices were dropped once the harm they caused was seen: the age of a custom does not show that it is right.')),
        ('D2', L('Quase todo mundo come carne. Vocês são minoria. Se fosse errado, ninguém faria.', "Almost everyone eats meat. You're a minority. If it were wrong, nobody would do it."),
         L('O que a maioria faz é certo.', 'What the majority does is right.'),
         L('Maiorias já aceitaram práticas hoje reconhecidas como injustas: contar quem faz não responde se é certo.', 'Majorities have accepted practices now recognized as unjust: counting who does something does not answer whether it is right.')),
        ('D9', L('Não é crime. Se é vendido no mercado, pode.', "It's not a crime. If it's sold in the supermarket, it's allowed."),
         L('O que é legal é moralmente aceitável.', 'What is legal is morally acceptable.'),
         L('Leis mudam justamente quando se percebe que permitiam algo errado: o juízo moral vem antes da lei, não depois.', 'Laws change precisely when people see that they allowed something wrong: the moral judgment comes before the law, not after it.')),
        ('E1', L('Cada um come o que quer. Eu respeito a sua escolha, respeite a minha.', 'Everyone eats what they want. I respect your choice; respect mine.'),
         L('O que eu escolho comprar é assunto só meu, mesmo quando afeta outros.', 'What I choose to buy is my business alone, even when it affects others.'),
         L('Uma escolha é só pessoal quando afeta só quem escolhe; quando há uma vítima, ela deixa de ser assunto só de quem escolhe.', 'A choice is purely personal only when it affects only the one choosing; when there is a victim, it stops being the chooser\'s business alone.')),
        ('J6', L('Eu sei, mas carne é gostosa demais. Não vivo sem um churrasco.', "I know, but meat is just too good. I can't live without a barbecue."),
         L('O prazer de quem come justifica o dano a quem é comido.', 'The pleasure of the one who eats justifies the harm to the one who is eaten.'),
         L('Ninguém aceita essa premissa quando o prazer de alguém custa o sofrimento de uma pessoa; falta explicar por que ela valeria aqui.', "Nobody accepts this premise when someone's pleasure costs a person suffering; what is missing is why it would hold here."),),
        ('I1', L('Você prefere testar em crianças? Sem ratos não haveria vacinas. A medicina precisa.', 'Would you rather test on children? Without rats there\'d be no vaccines. Medicine needs it.'),
         L('Se usar alguém traz benefícios para muitos, o uso é justificado.', 'If using someone benefits many, the use is justified.'),
         L('A mesma premissa autorizaria experimentos em humanos sem consentimento, que a ética médica rejeita desde o Código de Nuremberg, de 1947.', 'The same premise would allow experiments on humans without consent, which medical ethics has rejected since the Nuremberg Code of 1947.')),
    )]
    assert all(p['c'] in ARGS for p in prem), [p['c'] for p in prem if p['c'] not in ARGS]
    dados_ = json.dumps(dict(cartas=cartas, cadeias=cad, premissas=prem), ensure_ascii=False).replace('</', '<\\/')
    corpo = cabeca('<a href="./">Início</a>', 'Treinar respostas', 'Leia a objeção, pense no que diria e compare com a falha principal. Escolha uma família, ou siga uma conversa do jeito que ela costuma acontecer.') + f'''<section class="secao"><div class="wrap estreito"><noscript><style>.filtros,.flash,.flash-b{{display:none!important}}</style><p>Os cartões de treino precisam de JavaScript. Sem ele, veja <a href="index.html#argumentos">todos os argumentos</a>, com as respostas.</p></noscript><div class="filtros"><label for="t-mod" class="so-leitor">O que treinar</label><select id="t-mod" class="sel"><option value="todos">Todos os argumentos, em ordem aleatória</option><option value="premissa">Encontre a premissa oculta</option><optgroup label="Conversas típicas">{opc}</optgroup><optgroup label="Famílias">{ops}</optgroup></select></div>
<div class="flash" id="flash" aria-live="polite"><p class="flash-m"><span id="t-cod"></span><span id="t-pos"></span></p><p class="flash-q" id="t-q"></p><p class="fino" id="t-dica" hidden>Que princípio, não dito, leva da frase à conclusão?</p><div id="t-res" hidden><p class="ti" id="t-fa">A falha principal</p><p class="ti" id="t-po" hidden>A premissa oculta</p><p id="t-r"></p><p class="fino" id="t-x" hidden></p><a id="t-l" href="#flash">Ver a resposta completa →</a></div></div>
<div class="flash-b"><button class="btn" id="t-ver" type="button">Mostrar a resposta</button><button class="btn alt" id="t-sabia" type="button" hidden>Eu sabia</button><button class="btn alt" id="t-rever" type="button" hidden>Preciso rever</button></div><p id="t-placar" class="ev"></p>
<p class="fino" style="margin-top:26px">No modo "Encontre a premissa oculta", a frase vem como costuma ser dita, sem o princípio que a liga à conclusão. Tente escrever esse princípio antes de ver a resposta: é ele que o bloco "Extrapolações" de cada capítulo testa. Veja <a href="comece-aqui.html#analisar">como analisar um argumento</a>.</p></div></section><script type="application/json" id="t-dados">{dados_}</script>'''
    page('treino.html', 'Treinar respostas', L('Treine respostas às objeções ao veganismo com cartões: leia o argumento, pense no que diria e compare com a falha principal.', "Practice answers to objections to veganism with cards: read the argument, think about what you'd say and compare it with the main flaw."), corpo, 'treino.html', 'WebPage')

def cartao_fam(f, pre=''):
    return f'<a class="cartao" style="--c:{f["cor"]}" href="{pre}familias/{f["c"].lower()}.html"><span class="cod">{L("Família", "Family")} {f["c"]} · {f["n"]} {L("argumentos", "arguments")}</span><h3>{e(f["nome"])}</h3><p>{e(f["perg"])}</p></a>'

def comece():
    blocos = ['Formulação: a frase do dia a dia e a versão mais forte, com premissas numeradas', 'Como pode aparecer: outras formas do mesmo argumento', 'Resposta para crianças: linguagem de 8 a 10 anos, sem culpa nem choque', 'Réplica: o que dizer à pessoa, com a falha central e uma pergunta de retorno', 'Resposta completa: validade, evidências, a melhor tréplica e por que ela também falha', 'Conexões: o que costuma vir antes e depois', 'Erros de raciocínio: lógicos, epistemológicos e morais', 'Contradições: onde o argumento colide com outras crenças da própria pessoa', 'Vieses: os mecanismos psicológicos que o tornam convincente', 'Extrapolações: o que se seguiria se o princípio valesse para humanos, um teste por contraexemplo', 'O que o argumento acerta: as concessões honestas']
    corpo = cabeca('<a href="./">Início</a>', 'Comece aqui', 'Este guia reúne os argumentos usados para justificar a exploração animal ou rejeitar o veganismo, organizados para você encontrar a resposta de que precisa sem ler tudo.') + f'''<section class="secao"><div class="wrap estreito artigo">
<h2>O critério de fundo</h2><p>Se um ser é senciente, ou seja, pode ser prejudicado ou beneficiado pelo que lhe acontece, seus interesses contam moralmente. Uma justificativa para ignorar esses interesses só é válida se sobreviver a três testes: coerência lógica, suporte empírico e consistência quando aplicada a casos humanos equivalentes.</p>
<h2>Cinco compromissos</h2><ol><li><strong>Honestidade intelectual:</strong> apresentar a versão mais forte de cada argumento, reconhecer o que ele acerta e não fazer afirmação empírica sem fonte.</li><li><strong>Rigor em três planos:</strong> lógico (o argumento é válido?), epistemológico (as premissas têm respaldo na evidência?) e moral (o critério é coerente e relevante?).</li><li><strong>Sencientismo:</strong> a senciência é o critério fundador da inclusão moral. Espécie, inteligência, utilidade ou afeto humano não são.</li><li><strong>Antiespecismo e justiça:</strong> interesses semelhantes merecem consideração semelhante, seja qual for a espécie de quem os tem.</li><li><strong>Parcimônia:</strong> preferir o critério mais simples que explica nossos juízos morais mais firmes, sem exceções criadas sob medida para proteger hábitos.</li></ol>
<p>Derrubar espantalhos enfraqueceria o guia e faria dele aquilo que critica. Por isso a versão mais forte de cada argumento vem antes da resposta.</p>
<h2>Como usar</h2><ul><li><strong>Para debater:</strong> localize a objeção pelo <a href="index.html#argumentos">código ou pela busca</a> e siga o <a href="mapa.html">mapa de conexões</a> para antecipar a próxima. A letra indica a família e o número, a posição dentro dela.</li><li><strong>Para reconhecer:</strong> o bloco "Como pode aparecer" mostra as outras formas em que o argumento costuma ser dito ou escrito.</li><li><strong>Para ensinar:</strong> use a resposta para crianças e a curta. As camadas técnicas ficam para quem quer se aprofundar. Um exercício para a turma: listar atos claramente errados, claramente permitidos e duvidosos, perguntar o que torna errados os da primeira lista e só então perguntar se seria permitido tratar humanos como tratamos os animais na fazenda, no laboratório ou na indústria de peles (proposto por Nathan Nobis em <em>Animals &amp; Ethics 101</em>, p. 13–14).</li><li><strong>Para debater com quem parte de uma teoria política:</strong> as <a href="objecoes-politicas.html">objeções políticas</a> mostram, teoria por teoria, por que excluir os animais contradiz o princípio de cada uma.</li><li><strong>Para pesquisar:</strong> os índices de <a href="falacias.html">falácias</a> e <a href="vieses.html">vieses</a> permitem atravessar o catálogo por tipo de erro.</li></ul>
<h2>Argumentos diretos e indiretos</h2><p>Um argumento é <strong>direto (DIR)</strong> quando alguma de suas premissas trata do bem ou do mal dos animais, ou de se é justo prejudicá-los: se eles sentem, se o indivíduo conta, se usá-lo ou matá-lo é errado. Também é direto quando invoca a tradição, a natureza ou a liberdade para justificar o dano. É <strong>indireto (IND)</strong> quando as premissas tratam de outra coisa: alegam que a exploração é necessária para a saúde, que o veganismo é inviável, caro, ruim para o ambiente ou ineficaz, ou que quem o defende não merece crédito. A classificação vale para cada argumento, e algumas famílias reúnem os dois tipos.</p><p>Mesmo que um argumento indireto fosse verdadeiro, ele justificaria apenas exceções, nunca a exploração em geral. Por isso a Parte DIR vem primeiro.</p><h3 id="indiretos">Por que os argumentos indiretos não bastam</h3>{IND_TEXTO}<h3 id="respostas">Argumentos e respostas: os dois podem ser diretos ou indiretos</h3><p>Direto e indireto descrevem o que um argumento afirma, e não como se responde a ele. A resposta também pode ser direta, quando trata do que acontece com os animais e de se isso é justo, ou indireta, quando fala de saúde, ambiente, economia ou praticidade. Isso dá quatro situações:</p><ul><li><strong>Argumento direto, resposta direta.</strong> É o caminho principal. A "sempre fizemos isso" se responde que a tradição não torna justo um dano, como mostra a história de tantas práticas abandonadas (<a href="argumentos/d1.html">D1</a>).</li><li><strong>Argumento direto, resposta indireta.</strong> É trocar de assunto. Responder a "é natural comer carne" com "carne vermelha faz mal" deixa a objeção de pé e sugere que, se a carne fosse saudável, comer animais seria aceitável.</li><li><strong>Argumento indireto, resposta indireta.</strong> Serve para corrigir os fatos: a "precisamos de proteína animal" se responde que uma alimentação vegetal bem planejada supre as necessidades (<a href="argumentos/g2.html">G2</a>). É útil, mas não basta.</li><li><strong>Argumento indireto, resposta direta.</strong> Completa a anterior: mesmo que houvesse um benefício, ele não mostraria que é justo fazer alguém sofrer e morrer para obtê-lo. Por isso cada capítulo de argumento indireto termina devolvendo a conversa à questão moral.</li></ul><p>As respostas indiretas, usadas como defesa do veganismo, são recusadas por muitos ativistas e filósofos dos direitos animais, porque deixam de lado o respeito aos próprios animais e podem levar a conclusões opostas, como a carne "sustentável" ou a criação de insetos. O guia as usa só para corrigir fatos, e sempre ao lado de uma resposta direta. A página <a href="argumentos-ruins.html">Pare de dizer isso</a> reúne exemplos de respostas indiretas que costumam sair pela culatra, como "vire vegano pelo planeta".</p>
<h2 id="analisar">Como analisar um argumento</h2><p>Antes de responder, reconstrua o argumento: escreva as premissas e a conclusão de modo que a conclusão se siga delas. Três regras ajudam:</p><ol><li><strong>Fixe a quantidade.</strong> A frase fala de todos, de alguns ou de quais? Se "animais não sentem dor" vale para todos, basta um contraexemplo para derrubá-la; se vale só para alguns, não diz nada sobre os outros.</li><li><strong>Esclareça as palavras ambíguas.</strong> "Natural", "necessário", "pessoa" e "direito" costumam mudar de sentido no meio da conversa. Fixe um sentido e mantenha-o até o fim (é o <a href="falacias.html">equívoco</a>).</li><li><strong>Escreva a premissa oculta.</strong> A frase do dia a dia quase sempre deixa de fora o princípio que leva à conclusão. Escrevê-lo mostra onde está a discordância, e o bloco "Extrapolações" de cada capítulo testa esse princípio. Para praticar, use o modo "Encontre a premissa oculta" em <a href="treino.html">Treinar respostas</a>.</li></ol>
<h3 id="descrever">Descrever não é avaliar</h3><p>É comum ouvir frases como "do ponto de vista estritamente biológico" ou "do ponto de vista ecológico", seguidas de uma conclusão sobre o que é certo. Mas a biologia e a ecologia não têm um ponto de vista moral, assim como a matemática não tem. Elas descrevem e explicam: que o leão caça, que uma população cresce quando perde seus predadores, que o corpo humano digere carne e plantas. Dizer que algo é bom, ruim, permitido ou errado é atribuir um valor, e esse passo exige uma premissa moral, que não vem da descrição. É a distinção que o filósofo David Hume apontou entre o que <em>é</em> e o que <em>deve ser</em>; pular de um para o outro é a <a href="falacias.html#lei-de-hume-do-e-ao-deve">falácia do é-deve</a>, também chamada de Lei de Hume, e, quando o fato invocado é a natureza, o apelo à natureza (veja <a href="argumentos/c1.html">C1</a> e <a href="argumentos/c5.html">C5</a>).</p><p>Isso não diminui a ciência. Os fatos importam, e muitas vezes decidem a discussão, como saber se um animal sente dor. Mas a ciência informa a ética, e não a substitui. Vale notar também que alguns termos usados na ciência já trazem um valor embutido, como "praga", "espécie invasora" ou "saúde do ecossistema": eles descrevem um efeito do ponto de vista de algum interesse humano ou ambiental, e não dizem nada, por si, sobre o que se deve aos animais que vivem ali.</p>
<h3>Condição necessária e condição suficiente</h3><p>Uma condição é <strong>suficiente</strong> quando basta: se X, então Y. É <strong>necessária</strong> quando sem ela não há Y: só se X, então Y. Quem defende os animais costuma propor uma condição suficiente para alguém contar moralmente, como ser senciente. Quem defende o uso costuma propor condições necessárias exigentes, como razão, linguagem ou deveres, e então precisa explicar os humanos que não as têm, como bebês e pessoas com deficiência cognitiva profunda (ver <a href="argumentos/a15.html">A15</a> e <a href="argumentos/a18.html">A18</a>). Uma condição suficiente não precisa ser a única: dizer que a senciência basta não nega que outras coisas também contem.</p>
<h3>Permitido, obrigatório, proibido e além do dever</h3><p>"Certo" é uma palavra ambígua. Uma ação é <strong>permitida</strong> quando não é errada; <strong>obrigatória</strong> quando deixar de fazê-la é errado; <strong>proibida</strong> quando fazê-la é errado; e <strong>supererrogatória</strong> quando é boa e admirável, mas vai além do dever. Vale perguntar de qual se trata: "não é errado comer carne" diz que é permitido; "admiro quem é vegano, mas não é para todo mundo" trata o veganismo como algo além do dever. O guia sustenta que deixar de financiar um dano evitável é um dever, e não um gesto heroico (ver <a href="argumentos/e10.html">E10</a> e <a href="argumentos/e14.html">E14</a>).</p>
<h3 id="contraexemplo">Testar um princípio com contraexemplos</h3><p>Um princípio geral, como "só tem direitos quem tem deveres", cai diante de um único caso que cumpre a condição dele e contraria a conclusão: um <a href="glossario.html#contraexemplo">contraexemplo</a>. O passo a passo tem três etapas: identifique o princípio que o argumento usa, procure um caso em que ele dá um resultado que a própria pessoa rejeita e peça que ela reveja o princípio ou aponte a diferença entre os casos. É o que faz o bloco "Extrapolações" de cada capítulo: aplica o princípio a casos humanos equivalentes, como os de bebês e de pessoas com deficiência cognitiva profunda.</p>
<h3 id="casos-firmes">Partir dos juízos mais firmes</h3><p>Outro caminho parte de juízos morais em que quase todos concordam, como o de que o racismo e o sexismo são errados, ou o de que o <a href="https://www.cdc.gov/tuskegee/about/index.html" target="_blank" rel="noopener">estudo de Tuskegee</a>, em que o serviço de saúde pública dos Estados Unidos acompanhou de 1932 a 1972 homens negros com sífilis sem tratá-los, mesmo depois que a penicilina se tornou disponível, foi um crime. Depois pergunta qual princípio explica melhor esses juízos. É uma <a href="glossario.html#inferencia-para-a-melhor-explicacao">inferência para a melhor explicação</a> aplicada à moral. Peter Singer chega por esse caminho à igual consideração de interesses, e Tom Regan, aos direitos de quem é sujeito de uma vida. Se o princípio que melhor explica os casos humanos vale também para muitos animais, sobram três saídas coerentes: aceitar a consequência para os animais, rever o juízo sobre os humanos ou apontar uma diferença relevante entre os casos. É o que pede o compromisso de parcimônia.</p>
<h3 id="conclusao-premissa">Quando a conclusão vira premissa</h3><p>Algumas objeções começam pelo ponto em disputa: "experimentar em animais é permitido; se a teoria de Regan fosse verdadeira, seria errado; logo, a teoria é falsa". O argumento é válido, mas a primeira premissa é justamente o que se discute. Usada sem razões, ela pressupõe o que deveria provar, como numa <a href="falacias.html#peticao-de-principio">petição de princípio</a>. A resposta é perguntar: "por que essa premissa é verdadeira?". O mesmo vale para "temos o direito de comer animais", que, sem outra razão, só repete que comer animais não é errado. E todo argumento válido pode ser invertido: quem rejeita a conclusão pode rejeitar uma das premissas. Entre os dois lados, vence quem tiver as premissas mais bem fundamentadas (ver <a href="argumentos/a8.html">A8</a> e <a href="argumentos/c10.html">C10</a>).</p>
<p class="fino">As três regras e as distinções desta seção seguem Nathan Nobis, <a href="https://animalethics101.blogspot.com/p/nathan-nobis.html" target="_blank" rel="noopener"><em>Animals &amp; Ethics 101</em></a> (Open Philosophy Press, 2016), p. 7–12, 29–31, 33, 39 e 40.</p>
<h2>Os 11 blocos de um capítulo completo</h2><ol>{"".join(f"<li>{e(b)}</li>" for b in blocos)}</ol><p>O bloco "Extrapolações" é um teste por <a href="glossario.html#contraexemplo">contraexemplo</a>: mostra o que o princípio do argumento permitiria fazer com humanos (veja <a href="#contraexemplo">como testar um princípio</a>).</p><p>Comece por <a href="argumentos/a8.html">A8, "São só animais"</a>, o capítulo-raiz: é onde a maioria das cadeias de objeções termina.</p>
</div></section>'''
    page('comece-aqui.html', 'Comece aqui', L('Como usar o guia: o critério da senciência, os cinco compromissos, a diferença entre argumentos diretos e indiretos, como analisar um argumento e os 11 blocos de cada capítulo.', 'How to use the guide: the sentience criterion, the five commitments, the difference between direct and indirect arguments, how to analyze an argument and the 11 blocks of each chapter.'), corpo, 'comece-aqui.html')

# Tipos de exploração (2026-11-15): os argumentos reunidos pela prática, de várias famílias, para quem chega com uma pergunta específica.
EXPLORACAO = [
    ('Alimentação', 'Food', 'Carne, leite, ovos e frutos do mar: o bem-estar na criação, no transporte e no abate.', 'Meat, milk, eggs and seafood: welfare in farming, transport and slaughter.',
     ['B1', 'B3', 'B4', 'B5', 'B6', 'B8', 'B9', 'B10', 'B11', 'B12', 'B13', 'F9']),
    ('Trocas e reduções', 'Swaps and reductions', 'Quem come menos carne, corta só a carne ou troca por frango e peixe, e as trocas que aumentam o número de vítimas.', 'Eating less meat, cutting out only meat, or swapping it for chicken and fish, and the swaps that increase the number of victims.',
     ['J8', 'J9', 'J10', 'J11']),
    ('Pesquisa, ensino e saúde', 'Research, teaching and health', 'Testes, cosméticos, aulas com animais, órgãos de porco e medicina tradicional.', 'Testing, cosmetics, teaching with animals, pig organs and traditional medicine.',
     ['I1', 'I3', 'I4', 'I5', 'I6', 'I7']),
    ('Vestuário', 'Clothing', 'Couro, pele, lã, seda e plumas.', 'Leather, fur, wool, silk and down.', ['I8', 'I9', 'I10', 'I11']),
    ('Mel, carmim e cosméticos', 'Honey, carmine and cosmetics', 'Mel, corante de cochonilha e produtos "cruelty free" que ainda usam animais.', 'Honey, cochineal dye and "cruelty-free" products that still use animals.', ['I12', 'I13', 'I14']),
    ('Entretenimento e turismo', 'Entertainment and tourism', 'Zoológicos, aquários, falsos santuários, safáris, rodeios, touradas, circos e animais na mídia.', 'Zoos, aquariums, fake sanctuaries, safaris, rodeos, bullfights, circuses and animals in media.',
     ['I15', 'I16', 'I17', 'I18', 'I19', 'I20', 'I21', 'I22', 'I23', 'I24']),
    ('Esporte e montaria', 'Sport and riding', 'Cavalos montados, corridas de cavalos e de galgos.', 'Ridden horses, horse racing and greyhound racing.', ['I29', 'I25']),
    ('Pesca e caça', 'Fishing and hunting', 'Pescar e soltar, pescar para comer, caça de troféu e caça de controle.', 'Catch and release, fishing for food, trophy hunting and population-control hunting.',
     ['I26', 'I27', 'I28', 'H19']),
    ('Trabalho', 'Work', 'Carroças e charretes, cães-guia, de assistência, policiais e farejadores.', 'Carts and carriages, guide, assistance, police and detection dogs.', ['I30', 'I31', 'I32']),
    ('Companhia', 'Companionship', 'Criação de raça, aves em gaiola, pets exóticos, coleiras de choque e a ração de cães e gatos.', 'Pedigree breeding, caged birds, exotic pets, shock collars and feeding dogs and cats.', ['I33', 'I34', 'I35', 'I36', 'I37']),
    ('Rituais religiosos', 'Religious rituals', 'Sacrifício de animais em cultos.', 'Animal sacrifice in worship.', ['D13']),
    ('Controle de pragas', 'Pest control', 'Insetos, escorpiões e outros animais pequenos mortos em casa.', 'Insects, scorpions and other small animals killed at home.', ['F6']),
    ('Defendidas pelo ambientalismo', 'Defended by environmentalism', 'Práticas apresentadas como sustentáveis: pecuária regenerativa, carne local, pesca sustentável, insetos, couro, canguru e o "boi bombeiro".', 'Practices presented as sustainable: regenerative grazing, local meat, sustainable fishing, insects, leather, kangaroo and "firefighter cattle".',
     ['H9', 'H10', 'H11', 'H13', 'H15', 'H16', 'H17', 'H18', 'H20']),
]

def tipos_exploracao():
    for *_, cs in EXPLORACAO:
        assert all(c in ARGS for c in cs), [c for c in cs if c not in ARGS]
    grupos = ''.join(
        f'<h2 style="margin:0 0 6px">{e(L(n, ne))}</h2><p style="margin:0 0 14px">{e(L(d, de))}</p><div class="grade" style="margin-bottom:34px">{"".join(cartao(ARGS[c]) for c in cs)}</div>'
        for n, ne, d, de, cs in EXPLORACAO)
    corpo = cabeca('<a href="./">Início</a>', L('Tipos de exploração', 'Types of exploitation'),
                   L('Cada uso de animais vem com as suas próprias justificativas. Aqui os argumentos estão reunidos pela prática, da alimentação à companhia, para quem chega com uma pergunta específica.',
                     'Each use of animals comes with its own justifications. Here the arguments are grouped by practice, from food to companionship, for anyone arriving with a specific question.')) + \
        f'<section class="secao"><div class="wrap">{grupos}<p class="fino">{L("Os argumentos continuam nas suas famílias; esta página é outra forma de encontrá-los. Veja também as", "The arguments remain in their families; this page is another way to find them. See also")} <a href="familias.html">{L("14 famílias", "14 families")}</a>.</p></div></section>'
    page('exploracao.html', L('Tipos de exploração', 'Types of exploitation'),
         L('Argumentos sobre cada prática: criação para alimentação, couro e lã, testes, zoológicos e falsos santuários, safáris, corridas, pesca, caça, cães de trabalho e criação de raça.',
           'Arguments about each practice: farming for food, leather and wool, testing, zoos and fake sanctuaries, safaris, racing, fishing, hunting, working dogs and pedigree breeding.'),
         corpo, 'exploracao.html', 'CollectionPage')

def familias():
    corpo = cabeca('<a href="./">Início</a>', 'As 14 famílias', 'Argumentos parecidos erram de modo parecido. Cada família reúne objeções com a mesma pergunta de fundo e o mesmo tipo de erro dominante.') + '<section class="secao"><div class="wrap">' + ''.join(f'<h2 style="margin:0 0 14px">{L("Parte", "Part")} {p}: {L("argumentos " + t, t + " arguments")}</h2>' + (f'<div class="aviso-ind largo"><span>Sobre os argumentos indiretos</span>{IND_TEXTO.replace(chr(34)+"argumentos/", chr(34)+"argumentos/")}</div>' if p == 'IND' else '') + f'<div class="grade" style="margin-bottom:34px">{"".join(cartao_fam(f) for f in FAMILIAS.values() if f["parte"] == p)}</div>' for p, t in (('DIR', L('diretos', 'direct')), ('IND', L('indiretos', 'indirect')))) + '</div></section>'
    page('familias.html', 'As 14 famílias', L('As catorze famílias de argumentos contra o veganismo e o antiespecismo, de senciência e status moral a animais selvagens, o futuro e os motivos de ex-veganos, com a pergunta de fundo de cada uma.', 'The fourteen families of arguments against veganism and antispeciesism, from sentience and moral status to wild animals, the future and ex-vegans\' reasons, with the underlying question of each.'), corpo, 'familias.html', 'CollectionPage')
    for c, f in FAMILIAS.items():
        extra = f'<p class="tese" style="--c:{f["cor"]}"><strong>Pergunta de fundo:</strong> {e(f["perg"])}<br/><strong>Erro dominante:</strong> {e(f["erro"])}</p>'
        if f['mista']: extra += '<p class="nota-mista">Esta família reúne argumentos diretos e indiretos. Cada capítulo indica de que tipo é o argumento.</p>'
        elif f['parte'] == 'IND': extra += aviso_ind(c, 'Família de argumentos indiretos')
        corpo = cabeca('<a href="../">Início</a> / <a href="../familias.html">Famílias</a>', f'{c}. {e(f["nome"])}', L(f'{f["n"]} argumentos da Parte {f["parte"]}.', f'{f["n"]} arguments in Part {f["parte"]}.'), extra) + f'<section class="secao"><div class="wrap"><h2 class="so-leitor">{L("Argumentos desta família", "Arguments in this family")}</h2><div class="grade">{"".join(cartao(a, "../") for a in f["args"])}</div></div></section>'
        page(f'familias/{c.lower()}.html', f'Família {c}: {f["nome"]}', L(f'{f["n"]} argumentos sobre {f["nome"].lower()}. {f["perg"]} Erro dominante: {f["erro"]}.', f'{f["n"]} arguments about {f["nome"].lower()}. {f["perg"]} Dominant error: {f["erro"]}.'), corpo, 'familias.html', 'CollectionPage', [('Famílias', 'familias.html')])

def _nome_erro(t):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKD', html.unescape(t).lower()).encode('ascii', 'ignore').decode()).strip()
import unicodedata
_LINHAS_CACHE = {}
def linha_erro(c, sec, nome):
    """Como a falácia (seção 7) ou o viés (seção 9) aparece no capítulo c, na língua do build; None se o capítulo não o cita."""
    pasta = os.path.join(ROOT, 'data', 'en', 'capitulos_md') if EN else os.path.join(ROOT, 'data', 'capitulos_md')
    chave_ = (c, sec)
    if chave_ not in _LINHAS_CACHE:
        arq = os.path.join(pasta, f'{c}.md'); linhas = []
        if os.path.exists(arq):
            t = open(arq, encoding='utf-8').read().replace('\r\n', '\n'); i = t.find(f'\n## {sec}.')
            if i >= 0:
                j = t.find('\n## ', i + 5)
                for l in t[i:j].split('\n'):
                    if l.startswith('|') and not l.startswith('| ---'): linhas.append([x.strip() for x in l.strip('|').split('|')])
        _LINHAS_CACHE[chave_] = linhas[1:]
    idx = 1 if sec == 7 else 0
    alvo = _nome_erro(nome); base = _nome_erro(re.sub(r'\(.*?\)', '', nome))
    for r in _LINHAS_CACHE[chave_]:
        if len(r) <= idx + 1: continue
        cel = _nome_erro(r[idx])
        if cel == alvo or cel == base or (len(base) > 6 and (base in cel or cel in alvo)):
            return re.sub(r'\s*\(\[[^\]]*\]\([^)]*\)\)', '', r[idx + 1]).strip()
    return None

def _md_inline(t):
    """Markdown simples de uma célula de tabela: [texto](url), **negrito** e *itálico*."""
    t = e(t)
    t = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', lambda m: f'<a href="{m[2]}">{m[1]}</a>', t)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    return re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', t)

def _area(c):
    if c[0] == 'N':
        k = int(c[1:])
        return 2 if 21 <= k <= 26 else 1
    return 0

def liga_erros(pag):
    """Nos capítulos, o nome de cada falácia (seção 7) e de cada viés (seção 9) leva à página dele."""
    for lista, pasta, rot in ((FALACIAS, 'falacias', L('Sobre esta falácia', 'About this fallacy')), (VIESES, 'vieses', L('Sobre este viés', 'About this bias'))):
        for i in lista:
            u = f'../{pasta}/{slug(i["pt"])}.html'
            nome = re.escape(e(i['n']))
            if pasta == 'falacias':
                pag = re.sub(r'(<summary>' + nome + r'</summary><div>)(.*?)(</div></details>)', lambda m: m[1] + m[2] + f' <a class="mais-erro" href="{u}">{rot} →</a>' + m[3], pag)
            else:
                pag = pag.replace(f'<div class="cartao vies"><h3>{e(i["n"])}</h3>', f'<div class="cartao vies"><h3><a href="{u}">{e(i["n"])}</a></h3>')
    return pag

def paginas_erros():
    """Uma página para cada falácia e cada viés: o que é, com uma analogia; onde aparece contra a defesa dos animais,
    separado por área; e quando quem defende os animais comete o mesmo erro (itens de Pare de dizer isso)."""
    areas = (L('Na exploração e no consumo de animais', 'In the exploitation and use of animals'),
             L('Na ajuda aos animais selvagens', 'In helping wild animals'),
             L('No longo prazo e nas novas mentes', 'In the long term and with new minds'))
    tags = {}
    for r in RUINS:
        for n in ERROS_T.RUINS_ERROS.get(r.get('frase_pt', r['frase']), []): tags.setdefault(n, []).append(r)
    for lista, pasta, idx_sec, textos, rotulo, rot_plural in ((FALACIAS, 'falacias', 7, ERROS_T.FAL, L('Falácia', 'Fallacy'), L('Falácias', 'Fallacies')),
                                                             (VIESES, 'vieses', 9, ERROS_T.VIE, L('Viés', 'Bias'), L('Vieses', 'Biases'))):
        for k, i in enumerate(lista):
            ex_pt, an_pt, ex_en, an_en = textos[i['pt']]
            explic, analog = (ex_en, an_en) if EN else (ex_pt, an_pt)
            grupos = {0: [], 1: [], 2: []}
            for c in i['cods']:
                if c not in ARGS: continue
                lin = linha_erro(c, idx_sec, i['n'])
                txt = _md_inline(lin) if lin else e(ARGS[c]['falha'])
                grupos[_area(c)].append(f'<li><a href="../argumentos/{c.lower()}.html"><strong>{c}</strong> {e(ARGS[c]["frase"])}</a>: {txt}</li>')
            n_ex = sum(len(v) for v in grupos.values())
            corpo = f'<h2>{L("O que é", "What it is")}</h2><p>{e(explic)}</p><p class="analogia"><strong>{L("Uma analogia", "An analogy")}:</strong> {e(analog)}</p>'
            corpo += f'<h2>{L("Como aparece contra a defesa dos animais", "How it shows up against the case for animals")}</h2>'
            if n_ex:
                corpo += '<p>' + L(f'No catálogo, {"este erro aparece em" if pasta == "falacias" else "este viés sustenta"} {n_ex} {"argumento" if n_ex == 1 else "argumentos"}. Cada um leva à resposta completa.',
                                   f'In the catalogue, {"this error appears in" if pasta == "falacias" else "this bias supports"} {n_ex} {"argument" if n_ex == 1 else "arguments"}. Each links to the full answer.') + '</p>'
                for a_, itens in grupos.items():
                    if itens: corpo += f'<h3>{areas[a_]}</h3><ul class="lista-erro">' + ''.join(itens) + '</ul>'
            rs = tags.get(i['pt'], [])
            corpo += f'<h2>{L("Quando quem defende os animais comete o mesmo erro", "When animal advocates make the same mistake")}</h2>'
            if rs:
                corpo += '<p>' + L('Para ser honesto: defensores dos animais também caem nisso. Estes itens de Pare de dizer isso mostram como, e o que dizer no lugar.',
                                   'To be honest: animal advocates fall into it too. These items from Stop saying this show how, and what to say instead.') + '</p><ul class="lista-erro">'
                corpo += ''.join(f'<li><a href="../ruins/{SLUG_RUIM[r["c"].lower()]}.html"><strong>{r["c"]}</strong> {e(r["frase"].rstrip("."))}</a>: {e(texto_card_ruim(r))}</li>' for r in rs) + '</ul>'
            else:
                corpo += '<p>' + L('O catálogo de <a href="../argumentos-ruins.html">Pare de dizer isso</a> ainda não registra um exemplo deste erro entre quem defende os animais. Isso não quer dizer que ele não aconteça: o cuidado vale para os dois lados.',
                                   'The <a href="../argumentos-ruins.html">Stop saying this</a> catalogue does not yet record an example of this error among animal advocates. That does not mean it does not happen: the same care applies to both sides.') + '</p>'
            ant, prox = (lista[k - 1] if k else None), (lista[k + 1] if k + 1 < len(lista) else None)
            pp = lambda x, t: f'<a href="../{pasta}/{slug(x["pt"])}.html"><small>{t}</small>{e(x["n"])}</a>'
            corpo += '<nav class="pass" aria-label="' + rot_plural + '">' + (pp(ant, L('Anterior', 'Previous')) if ant else '') + (pp(prox, L('Próxima', 'Next') if pasta == 'falacias' else L('Próximo', 'Next')) if prox else '') + '</nav>'
            corpo += f'<p class="fino"><a href="../{pasta}.html#{slug(i["n"])}">{L("Ver todas", "See all")}: {rot_plural.lower()}</a></p>'
            trilha = f'<a href="../">{L("Início", "Home")}</a> / <a href="../{pasta}.html">{rot_plural}</a>'
            pag = cabeca(trilha, e(i['n']), e(i['d'])) + f'<section class="secao"><div class="wrap estreito texto-erro">{corpo}</div></section>'
            desc = L(f'{rotulo} "{i["n"]}": o que é, uma analogia, como aparece contra o veganismo e o antiespecismo e quando defensores dos animais caem no mesmo erro.',
                     f'{rotulo} "{i["n"]}": what it is, an analogy, how it shows up against veganism and antispeciesism, and when animal advocates make the same mistake.')
            if len(desc) > 170: desc = desc[:167].rsplit(' ', 1)[0] + '…'
            page(f'{pasta}/{slug(i["pt"])}.html', i['n'], desc, pag, f'{pasta}.html', 'Article', [(rot_plural, f'{pasta}.html')],
                 titulo_seo=(lambda t: t if len(t) <= 70 else L(f'{i["n"]}: {rotulo.lower()}', f'{i["n"]}: a {rotulo.lower()}'))(L(f'{i["n"]}: {rotulo.lower()} no debate sobre os animais', f'{i["n"]}: a {rotulo.lower()} in the debate about animals')))

def indice_erro(path, titulo, cab, lede, itens, col):
    cards = ''
    for i in itens:
        cods = ''.join(f'<a href="argumentos/{c.lower()}.html" title="{e(ARGS[c]["frase"])}">{c}</a>' for c in i['cods'])
        pasta = 'falacias' if path.startswith('falacias') else 'vieses'
        cards += f'<div class="cartao erro" id="{slug(i["n"])}"><h3><a href="{pasta}/{slug(i["pt"])}.html">{e(i["n"])}</a></h3><p>{e(i["d"])}</p><div class="elos soltos">{cods or e(i["aparece"])}</div></div>'
    corpo = cabeca('<a href="./">Início</a>', titulo, lede) + f'<section class="secao"><div class="wrap"><div class="filtros"><input class="f-simples" type="search" placeholder="{L("Filtrar", "Filter")} {titulo.lower()}" aria-label="{L("Filtrar", "Filter")} {titulo.lower()}"/></div><h2 class="so-leitor">{titulo}</h2><div class="grade f-alvo">{cards}</div></div></section>'
    page(path, titulo, lede, corpo, path, 'CollectionPage')

def slug(s):
    import unicodedata
    return re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFD', s.lower()).encode('ascii', 'ignore').decode()).strip('-')

def mapa():
    cads = ''.join(f'<div class="cadeia"><h3>{e(n)}</h3><p style="margin:0 0 .6rem;font-size:.95rem">{e(d)}</p>{elos(cs, "<li class=fim><a href=\"#raizes\">Raízes</a></li>")}</div>' for n, d, cs in CADEIAS_LONGAS)
    tipicas = ''
    for ca in CADEIAS:
        rot =re.sub(r'\b([A-N]\d{1,2})\b', lambda m: lig(m[1]) if m[1] in ARGS else m[0], e(ca['fim']))
        tipicas += f'<div class="cadeia"><h3>{e(ca["n"])}</h3>{elos(ca["cods"])}<p style="margin:.6rem 0 0;font-size:.95rem">Costuma terminar em: {rot}</p></div>'
    corpo = cabeca('<a href="./">Início</a>', 'Mapa de conexões', 'Quem perde um argumento indireto costuma recuar para um direto, e vice-versa. Conhecer a cadeia ajuda a antecipar a próxima objeção.') + f'''<section class="secao" id="raizes"><div class="wrap"><div class="sec-cab"><h2>As três raízes</h2><p>Quase toda cadeia de objeções, quando esgotada, termina em uma destas três. As demais funcionam como camadas de proteção: responda à camada, mas mire a raiz.</p></div><div class="raizes">{"".join(cartao(ARGS[c]) for c in RAIZES)}</div></div></section>
<section class="secao areia"><div class="wrap estreito"><div class="sec-cab"><h2>As duas cadeias mais comuns</h2></div>{cads}</div></section>
<section class="secao"><div class="wrap estreito"><div class="sec-cab"><h2>Cadeias típicas</h2><p>Passe o mouse sobre um código para ver a frase, ou clique para abrir a resposta.</p></div>{tipicas}</div></section>
<section class="secao areia"><div class="wrap estreito artigo"><h2>Natural, normal, necessário e gostoso</h2><p>As famílias se encaixam nos "4Ns" de Piazza e colegas (2015), as quatro racionalizações mais comuns do consumo de carne: <strong>natural</strong> (<a href="familias/c.html">família C</a>), <strong>normal</strong> (<a href="familias/d.html">D</a> e <a href="familias/e.html">E</a>), <strong>necessário</strong> (<a href="familias/g.html">G</a>, <a href="familias/h.html">H</a> e <a href="familias/j.html">J</a>) e <strong>gostoso</strong> (<a href="argumentos/j6.html">J6</a>).</p></div></section>'''
    page('mapa.html', 'Mapa de conexões', L('Como as objeções ao veganismo se encadeiam, as três raízes onde quase toda conversa termina e as sequências mais comuns de argumentos.', 'How objections to veganism chain together, the three roots where almost every conversation ends and the most common sequences of arguments.'), corpo, 'mapa.html')

def cena(c, f, frase, abaixo):
    return f'<section class="cena" style="--c:{f["cor"]}"><div class="wrap"><p class="trilha"><a href="../">Início</a> / <a href="../familias/{f["c"].lower()}.html">{f["c"]}. {e(f["nome"])}</a> / Parte {f["parte"]}</p><div class="fala"><span class="selo-c">{c}</span><h1>"{e(frase)}"</h1></div>{abaixo}</div></section>'

def barra_leitura(c, title):
    """Barra de ações do capítulo (ouvir em pt-BR, como citar, imprimir ou PDF), como no Política Para Iniciantes. O JS está em assets/app.js."""
    ano, url = ATUALIZADO[:4], f'{SITE}/argumentos/{c.lower()}.html'
    abnt = L(f'{NOME.upper()}. {e(title)}. BiblioVerse, {ano}. Disponível em: {url}. Acesso em: {{ACESSO}}.',
             f'{NOME}. &quot;{e(title)}.&quot; <em>BiblioVerse</em>, {ano}, {url}. Accessed {{ACESSO}}.')  # em inglês, MLA no lugar da ABNT
    apa = f'{NOME}. ({ano}). <em>{e(title)}</em>. BiblioVerse. {url}'
    return (f'<div class="acoes-cap" data-abnt="{e(abnt)}" data-apa="{e(apa)}">'
            '<button type="button" data-acao="ouvir" aria-pressed="false"><span aria-hidden="true">▶</span> Ouvir</button>'
            '<button type="button" data-acao="citar"><span aria-hidden="true">❝</span> Como citar</button>'
            '<button type="button" data-acao="imprimir"><span aria-hidden="true">⎙</span> Imprimir ou PDF</button></div>')

def pagina_capitulo(c, ant, prox):
    a = ARGS[c]; f = FAMILIAS[a['fam']]
    tese, notas, abas, curta_html = capitulo(c)
    abaixo = f'<div class="tese-c" data-frase><span>A resposta em uma frase</span><p>{tese}</p></div>' + ''.join(f'<p class="notas">{n}</p>' for n in notas)
    if a['parte'] == 'IND': abaixo = aviso_ind(PARTE_IND.get(c, f['c']), 'Antes de responder: argumento indireto') + abaixo
    abaixo += barra_leitura(c, L(f'{c}. "{a["frase"].rstrip(".")}"', f"{c}. ‘{a['frase'].rstrip('.')}’"))
    tabs = ''.join(f'<button type="button" role="tab" id="tab-{i}" aria-controls="p-{i}" aria-selected="{"true" if not n else "false"}"><b>{e(t)}</b><small>{e(s)}</small></button>' for n, (i, t, s, _) in enumerate(abas))
    pans = ''.join(f'<div class="painel" role="tabpanel" id="p-{i}" aria-labelledby="tab-{i}">{h}</div>' for i, _, _, h in abas)
    pag = cena(c, f, a['frase'], abaixo) + f'<div class="abas-w"><div class="wrap"><div class="abas" role="tablist" aria-label="Partes do capítulo">{tabs}</div></div></div><div class="wrap paineis" style="--c:{f["cor"]}">{pans}{teorias_ligadas([c])}{passos(ant, prox)}</div>'
    resposta = html.unescape(re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', curta_html))).strip() or html.unescape(re.sub('<[^>]+>', '', tese))
    pag = liga_erros(pag)
    page(f'argumentos/{a["slug"]}.html', a['frase'], re.sub('<[^>]+>', '', tese), pag, TODOS, 'Article', trilha_fam(f), (a['frase'], resposta[:1200]), titulo_arg(a))

def trilha_fam(f):
    """2º nível da trilha (BreadcrumbList) dos argumentos: a página da família, como na trilha visível."""
    return [(f'{f["c"]}. {f["nome"]}', f'familias/{f["c"].lower()}.html')]

# Versões curtas da frase, só para o <title>, quando a frase inteira passaria de uns 62 caracteres (2026-11-27).
TITULO_CURTO_PT = {'F14': 'O lanche vegano veio com queijo, então tanto faz comer', 'H4': 'Monocultura vegetal destrói tanto quanto a pecuária', 'I24': 'Animais em filmes e anúncios são atores bem cuidados', 'I31': 'Cães-guia e de assistência são bem cuidados', 'I25': 'Cavalos de corrida e cães de esporte vivem bem', 'H16': 'Couro e lã são mais sustentáveis que sintéticos', 'N12': 'É impossível resolver o sofrimento na natureza', 'B16': 'É uma troca justa: a gente cuida, eles dão a carne', 'I5': 'Estudantes precisam praticar em animais', 'A5': 'Animais menos conscientes importam menos', 'B12': 'Foie gras é tradição, e patos comem muito por natureza', 'A26': 'Igualar animais a humanos com deficiência rebaixa os humanos', 'N21': 'Máquinas nunca vão sentir, IAs não precisam de direitos', 'N6': 'Não fomos nós que causamos, não temos obrigação de ajudar', 'N24': 'Não dá para planejar o longo prazo, o futuro é imprevisível', 'I21': 'O animal de rodeio é um atleta bem tratado', 'N25': 'O futuro será melhor, não precisamos nos preocupar', 'H14': 'O que importa é como a comida é cultivada', 'D13': 'Sacrifício de animais em rituais é liberdade de culto', 'B11': 'O transporte de animais vivos é regulamentado', 'N7': 'Os domésticos são responsabilidade nossa, os selvagens não', 'M6': 'Os veganos são chatos e autoritários', 'N20': 'Sencientistas dão o mesmo peso a insetos e mamíferos', 'N19': 'Sencientistas defendem antinatalismo para animais selvagens', 'N15': 'Sencientistas são contra a preservação das espécies', 'H3': 'Ser vegano não basta, só vale comer de horta sem veneno', 'C7': 'Somos animais e ninguém vive sem impacto', 'N23': 'Primeiro os humanos do futuro, não os animais', 'N10': 'Usar genética para acabar com o sofrimento é brincar de Deus', 'L13': 'Vegano que compra de trabalho escravo não é vegano', 'L15': 'Veganos não deveriam ver filmes nem jogar jogos violentos', 'K7': 'Veganos não deveriam entrar na política', 'L23': 'Criticar religiões de matriz africana é racismo'}
TITULO_CURTO_EN = {'F14': 'My vegan burger came with cheese, so I might as well eat it', 'I21': 'A rodeo animal is a well-treated athlete', 'L13': "A vegan who buys from slave labor isn't vegan", 'B17': "Animals don't mind, they even consent", 'I24': 'Animals in films and ads are well-cared-for actors', 'H3': "Being vegan isn't enough; only eat pesticide-free", 'L22': 'Comparing farming to slavery or the Holocaust is offensive', 'K13': "Everyone helps their own cause; you can't compare", 'B12': 'Foie gras is tradition, and ducks naturally eat a lot', 'I31': 'Guide and assistance dogs are well cared for', 'J12': "I don't want to feel left out when we eat together", 'H21': "If everyone goes vegan, we'll have to clear forests", 'B16': "It's a fair trade: we feed them, they give us meat", 'N12': "It's impossible to solve suffering in nature", 'H16': 'Leather and wool are more sustainable than synthetics', 'B11': 'Live animal transport is regulated', 'H4': 'Plant monoculture destroys as much as animal farming', 'N20': 'Sentientists give insects the same weight as mammals', 'N19': 'Sentientists support antinatalism for wild animals', 'B8': 'Stressed animals make bad meat, so farmers care', 'I30': "The cart is the carter's livelihood", 'N25': 'The future will be better, so why worry', 'K12': "The reason doesn't matter; health convinces more", 'A5': 'Less conscious animals matter less', 'N24': "We can't plan for the long term; the future is unpredictable", 'M6': 'Vegans are annoying and bossy', 'L23': 'Criticizing Afro-Brazilian religions is racist', 'C7': 'We are animals; no one lives without impact', 'H14': 'What matters is how food is grown'}
def titulo_ruim(fr_):
    """<title> das páginas de "Pare de dizer isso": a frase com o motivo; se passar de 62 caracteres, só a frase,
    e as frases muito longas são cortadas numa palavra, com reticências (2026-11-27)."""
    t = L(f'“{fr_}”: por que evitar este argumento', f'“{fr_}”: why to avoid this argument')
    if len(t) <= 62: return t
    suf = L(': evite', ': avoid it')  # curto, e diferente do título de um argumento com a mesma frase
    if len(fr_) + 2 + len(suf) <= 62: return f'“{fr_}”{suf}'
    corte = fr_[:59 - len(suf)].rsplit(' ', 1)[0].rstrip(' ,;:.')
    return f'“{corte}…”{suf}'

def titulo_arg(a):
    """<title> que diz que a página responde à frase (o <h1> continua só com a frase). Se passar de 62 caracteres,
    fica só a frase entre aspas, e as frases longas demais usam a versão curta de TITULO_CURTO."""
    f = (TITULO_CURTO_EN if EN else TITULO_CURTO_PT).get(a["c"], a["frase"])
    t = L(f'“{f}”: como responder', f'“{f}”: how to respond')
    return t if len(t) <= 62 else f'“{f}”'

def teorias_ligadas(cods, pre='../'):
    """Bloco "Teorias relacionadas": as objeções políticas e éticas (politicas.TEORIAS) que listam algum destes códigos em liga."""
    cods = set(cods); tons = list(CORES.values())
    ts = [(i, t) for i, t in enumerate(politicas.TEORIAS) if cods & {UNIDOS[x][0] if x in UNIDOS else x for x in t['liga']}]
    if not ts: return ''
    return (f'<h2>{L("Teorias relacionadas", "Related theories")}</h2><div class="nos">'
            + ''.join(f'<a class="no" style="--c:{tons[i % len(tons)]}" href="{pre}politicas/{t["s"]}.html"><b>{e(t["t"])}</b> {e(t["frase"])}</a>' for i, t in ts) + '</div>')

def passos(ant, prox):
    p = lambda c, r: f'<a href="{ARGS[c]["slug"]}.html"><small>{r}</small>{c}. {e(ARGS[c]["frase"])}</a>'
    return '<nav class="pass" aria-label="Outros argumentos">' + (p(ant, 'Anterior') if ant else '') + (p(prox, 'Próximo') if prox else '') + '</nav>'

def pagina_verbete(c, ant, prox):
    a = ARGS[c]; f = FAMILIAS[a['fam']]
    fal = [x for x in FALACIAS if c in x['cods']]; vie = [x for x in VIESES if c in x['cods']]
    cad = [ca for ca in CADEIAS if c in ca['cods']]
    abaixo = f'<div class="tese-c"><span>A falha principal</span><p>{e(a["falha"])}</p></div>'
    corpo = '<h2>Como pode aparecer</h2><div class="baloes">' + ''.join(f'<figure class="balao"><blockquote>"{e(x)}"</blockquote></figure>' for x in a['formas']) + '</div>'
    if a['parte'] == 'IND': corpo += '<div class="retorno"><span>Devolva à questão moral</span><p>Mesmo se fosse verdadeiro, este argumento indireto justificaria no máximo exceções. Os interesses dos animais contam?</p></div>'
    if fal or vie:
        corpo += '<h2>Erros e vieses ligados</h2><div class="grade-v">' + ''.join(f'<a class="cartao vies" href="../{p}.html#{slug(x["n"])}"><span class="cod">{r}</span><h3>{e(x["n"])}</h3><p>{e(x["d"])}</p></a>' for ls, p, r in ((fal, 'falacias', 'Falácia'), (vie, 'vieses', 'Viés')) for x in ls) + '</div>'
    if cad:
        corpo += '<h2>Em que conversa aparece</h2>' + ''.join(f'<div class="cadeia"><h3>Cadeia {e(ca["n"].lower())}</h3>{elos(ca["cods"], pre="../", atual=c)}</div>' for ca in cad)
    corpo += f'<p class="aviso">O capítulo completo deste argumento ainda está em preparação. {L("Veja a", "See")} <a href="../familias/{f["c"].lower()}.html">{L("família", "family")} {f["c"]}</a>: {e(f["perg"])}</p>'
    pag = cena(c, f, a['frase'], abaixo) + f'<div class="wrap paineis" style="--c:{f["cor"]}">{corpo}{teorias_ligadas([c])}{passos(ant, prox)}</div>'
    page(f'argumentos/{a["slug"]}.html', a['frase'], L(f'Como responder a "{a["frase"]}" {a["falha"]}.', f'How to answer "{a["frase"]}" {a["falha"]}.'), pag, TODOS, 'WebPage', trilha_fam(f), (a['frase'], a['falha']), titulo_arg(a))

def secao_cap(c, n, fonte=None):
    """Nós de uma seção (número n) de um capítulo."""
    out, dentro = [], False
    for no in (fonte or CAPS)[c]:
        if no.tag == 'paragraph' and no.get('heading') == '2':
            dentro = texto(no).startswith(f'{n}.')
            continue
        if dentro: out.append(no)
    return out

def grafo():
    """Para onde a conversa vai depois de cada objeção: conexões dos capítulos e cadeias do catálogo."""
    arestas = {}
    def liga_(a, b, porque):
        if a in ARGS and b in ARGS and a != b: arestas.setdefault(a, {}).setdefault(b, porque)
    for c in CAPS_PT:
        for t in secao_cap(c, 6, CAPS_PT):
            if t.tag != 'table': continue
            for r in t.findall('row')[1:]:
                cels = [texto(x) for x in r.findall('cell')]
                if len(cels) < 3: continue
                for x in codigos(cels[1]):
                    if cels[0].startswith('Vem depois'): liga_(c, x, cels[2])
                    elif cels[0].startswith('Vem antes'): liga_(x, c, cels[2])
    for ca in CADEIAS:
        cs = ca['cods'] + [x for x in codigos(ca['fim']) if x not in ca['cods']]
        for a, b in zip(cs, cs[1:]): liga_(a, b, f'Cadeia {ca["n"].lower()}')
    for a, vai in DEPOIS.items():
        for b, porque in vai: liga_(a, UNIDOS[b][0] if b in UNIDOS else b, porque)
    for n, _, cs in CADEIAS_LONGAS:
        cs = cs + ['A8'] if cs[-1] != 'A8' else cs
        for a, b in zip(cs, cs[1:]): liga_(a, b, n)
    for chave, porque in MOTIVOS.items():
        x, y = chave.split('>')
        if y in arestas.get(x, {}): arestas[x][y] = porque
    if EN:
        # motivo sem tradução na tabela: usa o do capítulo traduzido, quando ele tem a mesma ligação
        ja = {}
        for c in CAPS:
            for t in secao_cap(c, 6, CAPS):
                if t.tag != 'table': continue
                for r in t.findall('row')[1:]:
                    cels = [texto(x) for x in r.findall('cell')]
                    if len(cels) < 3: continue
                    for x in codigos(cels[1]):
                        if cels[0].startswith('Comes after'): ja.setdefault((c, x), cels[2])
                        elif cels[0].startswith('Comes before'): ja.setdefault((x, c), cels[2])
        for a, vai in arestas.items():
            for y in vai: vai[y] = en.MOTIVOS.get(vai[y]) or ja.get((a, y)) or en.motivo(vai[y])
    return arestas

def curta(c):
    if c not in CAPS: return ARGS[c]['falha']
    ps = [re.sub(r'\s+', ' ', texto(no)) for no in secao_cap(c, 4) if no.tag == 'paragraph' and not texto(no).startswith(('Pergunta de retorno', 'Question to ask back'))]
    return ' '.join(ps)

def raciocinio():
    G = grafo()
    entra = {}
    for a, bs in G.items():
        for b in bs: entra[b] = entra.get(b, 0) + 1
    nos = sorted(set(G) | set(entra), key=ORDEM.index)
    dados_ = {c: dict(f=ARGS[c]['frase'], r=curta(c), u=f'argumentos/{ARGS[c]["slug"]}.html', cor=FAMILIAS[ARGS[c]['fam']]['cor'], cap=c in CAPS, raiz=c in RAIZES, p=[[b, m] for b, m in G.get(c, {}).items()]) for c in nos}
    inicios = [c for c in ('C1', 'G2', 'B1', 'A15', 'H1', 'K1', 'D1', 'L1', 'F1', 'J4', 'E1') if c in dados_]
    js = json.dumps(dict(n=dados_, raizes=RAIZES), ensure_ascii=False).replace('</', '<\\/')
    opcoes = ''.join(f'<option value="{c}">{c}. {e(ARGS[c]["frase"])}</option>' for c in nos)
    chips = ''.join(f'<button type="button" class="chip" data-ini="{c}" style="--c:{FAMILIAS[c[0]]["cor"]}">{c}. {e(ARGS[c]["frase"])}</button>' for c in inicios)
    lista = ''
    for c in nos:
        vai = G.get(c, {})
        if not vai: continue
        itens = ''.join(f'<li><a href="argumentos/{b.lower()}.html"><b>{b}</b> {e(ARGS[b]["frase"])}</a><small>{e(m)}</small></li>' for b, m in vai.items())
        lista += f'<div class="rac-item" style="--c:{FAMILIAS[c[0]]["cor"]}"><h3><a href="argumentos/{c.lower()}.html"><span class="cod">{c}</span> {e(ARGS[c]["frase"])}</a></h3><ul>{itens}</ul></div>'
    n_ar = sum(len(v) for v in G.values())
    corpo = cabeca('<a href="./">Início</a>', 'O raciocínio antivegano', 'Quando uma objeção é respondida, raramente a conversa termina: ela pula para outra, e nem sempre a mesma. Escolha um argumento e veja a árvore de caminhos que o debate costuma tomar depois, ramo por ramo, até chegar a uma das raízes.') + f'''<section class="secao"><div class="wrap">
<div class="rac-topo"><p class="rac-num"><b>{len(nos)}</b> argumentos conectados por <b>{n_ar}</b> caminhos, a partir das cadeias do catálogo, das conexões de cada capítulo e de um mapeamento editorial deste guia.</p>
<div class="filtros"><label class="so-leitor" for="rac-sel">Começar por</label><select id="rac-sel" class="sel"><option value="">Escolha o argumento que você ouviu…</option>{opcoes}</select></div>
<p class="ti">Ou comece por uma abertura comum</p><div class="filtros rac-ini">{chips}</div></div>
<div id="rac" class="rac" hidden><div class="rac-esq"><p class="ti">A árvore da conversa</p><p class="rac-dica">Depois de cada objeção podem vir várias. Toque em <b>+</b> para abrir os caminhos de um ramo e no argumento para ver a resposta.</p>
<div class="rac-bot"><button type="button" class="btn alt peq" id="rac-mais">Abrir mais um nível</button><button type="button" class="btn alt peq" id="rac-menos">Recolher</button></div>
<div class="rac-arv" id="rac-arvore"></div></div>
<div class="rac-dir"><ol class="rac-trilha" id="rac-trilha" aria-label="Caminho percorrido"></ol>
<div class="rac-cartao" id="rac-atual"></div>
<div class="rac-bot"><button type="button" class="btn alt peq" id="rac-volta">← Voltar um passo</button><button type="button" class="btn alt peq" id="rac-zera">Recomeçar</button></div></div></div>
<script type="application/json" id="rac-dados">{js}</script>
<div class="sec-cab" style="margin-top:46px"><h2>Todas as conexões</h2><p>Cada argumento e os caminhos que a conversa costuma tomar depois que ele é respondido. As raízes A8, J6 e E15 são onde quase tudo termina; o <a href="mapa.html">mapa de conexões</a> mostra as cadeias completas.</p></div>
<div class="rac-lista">{lista}</div></div></section>'''
    page('raciocinio.html', 'O raciocínio antivegano', L('Para onde vai cada argumento antivegano depois de respondido: um guia interativo das conexões entre as objeções, até as três raízes onde quase toda conversa termina.', 'Where each anti-vegan argument goes once it is answered: an interactive guide to the connections between objections, down to the three roots where almost every conversation ends.'), corpo, 'raciocinio.html')

LIVRO_PDF = 'livro/guia-de-argumentacao-pelos-animais.pdf'  # copiado do _livro por tools/livro.py; só existe no site em português

def livro_html():
    """Tópico "O livro" do Sobre: capa, ISBN e o PDF para baixar. Só no site em português."""
    import livro_textos
    arq = os.path.join(ROOT, LIVRO_PDF)
    if EN or not os.path.exists(arq): return ''  # o livro aparece só no site em português
    mb = f'{os.path.getsize(arq) / 1e6:.1f}'.replace('.', ',' if not EN else '.')
    try:
        import pymupdf; pags = len(pymupdf.open(arq))
    except Exception: pags = 0
    url = LIVRO_PDF if not EN else f'{SITE_PT}/{LIVRO_PDF}'
    capa = 'livro/capa.webp' if not EN else f'{SITE_PT}/livro/capa.webp'
    dados = ' · '.join(x for x in [f'ISBN {livro_textos.ISBN}', L(f'{pags} páginas', f'{pags} pages') if pags else '', f'PDF, {mb} MB'] if x)
    texto = L('<p>O essencial do guia também está em livro: <strong>Guia de Argumentação Pelos Animais: respostas a mais de 290 argumentos contra o veganismo e o antiespecismo</strong>. São um argumento por página, com a frase como ela costuma ser dita, a falha principal, uma réplica para usar na hora e uma pergunta para manter a conversa aberta. Cada página tem um link para o capítulo completo no site, que continua sendo a versão mais completa e atualizada.</p><p>O PDF é gratuito e segue a mesma licença do site.</p>',
              '<p>The essentials of the guide are also available as a book, in Portuguese: <strong>Guia de Argumentação Pelos Animais</strong> (answers to more than 290 arguments against veganism and antispeciesism). Each page has one argument, with the sentence as it is usually said, the main flaw, a reply to use on the spot and a question to keep the conversation open, plus a link to the full chapter on the Portuguese site.</p><p>The PDF is free and under the same license as the site.</p>')
    botao = L('Baixar o livro (PDF)', 'Download the book (PDF, in Portuguese)')
    return (f'<div class="livro-box"><a href="{url}" download><img src="{capa}" width="240" height="340" loading="lazy" alt="{L("Capa do livro", "Book cover")}"/></a>'
            f'<div>{texto}<p class="livro-dados">{dados}</p><a class="btn" href="{url}" download>{botao}</a></div></div>')

def sobre():
    n_cap = len(set(CAPS) & set(ARGS))
    CONTEM = L(f'<p>São mais de {MAIS_N} argumentos catalogados, cada um com suas formas comuns e sua falha principal, e {"todos têm" if n_cap >= len(ARGS) else f"{n_cap} têm"} capítulo completo: a réplica, a desmontagem passo a passo, os erros e vieses, os testes de coerência e as conexões com os outros argumentos. O guia também traz {len(RUINS)} argumentos ruins que veganos deveriam abandonar e uma seção sobre o que vai além do veganismo.</p>',
               f'<p>More than {MAIS_N} arguments are catalogued, each with its common wordings and its main flaw, and {"every one has" if n_cap >= len(ARGS) else f"{n_cap} have"} a full chapter: the reply, the step-by-step rebuttal, the errors and biases, the consistency tests and the connections to other arguments. The guide also includes {len(RUINS)} weak arguments vegans should drop and a section on what goes beyond veganism.</p>')
    # como usar o site: do uso mais simples ao mais especializado
    USO = L('''<h2 id="como-usar">Como usar o site</h2><ol>
<li><strong>Responder comentários na internet.</strong> É o uso mais simples: busque a frase que você leu, copie a réplica ou gere uma imagem dela e publique na conversa, com o link do capítulo para quem quiser ler mais.</li>
<li><strong>Checar fatos em debates sobre veganismo e animais.</strong> Cada capítulo separa o que o argumento acerta do que ele erra e indica as fontes, o que ajuda a conferir um dado antes de repeti-lo ou contestá-lo.</li>
<li><strong>Treinar sistemas de IA para não serem especistas.</strong> Os argumentos, as respostas e a falha de cada um podem servir para montar conjuntos de dados e testes de avaliação de modelos de linguagem. Para isso, o site oferece versões em texto simples: <a href="llms.txt">llms.txt</a>, o índice, e <a href="llms-full.txt">llms-full.txt</a>, com todos os argumentos e a falha de cada um.</li>
<li><strong>Ativismo e debates em tempo real.</strong> Em conversas na rua, em eventos ou em debates ao vivo, o guia serve de consulta rápida, inclusive por meio de assistentes de IA em dispositivos vestíveis, como óculos e fones, que podem buscar a resposta durante a conversa.</li></ol>''',
            '''<h2 id="how-to-use">How to use the site</h2><ol>
<li><strong>Replying to comments online.</strong> The simplest use: search for the sentence you read, copy the reply or make an image of it and post it in the thread, with the link to the chapter for anyone who wants to read more.</li>
<li><strong>Fact-checking in debates about veganism and animals.</strong> Each chapter separates what the argument gets right from what it gets wrong and points to the sources, which helps you check a claim before repeating or challenging it.</li>
<li><strong>Training AI systems not to be speciesist.</strong> The arguments, the answers and the flaw in each one can be used to build datasets and evaluation tests for language models. For this, the site offers plain-text versions: <a href="llms.txt">llms.txt</a>, the index, and <a href="llms-full.txt">llms-full.txt</a>, with every argument and its flaw.</li>
<li><strong>Activism and real-time debates.</strong> In street conversations, at events or in live debates, the guide works as a quick reference, including through AI assistants on wearable devices, such as glasses and earbuds, that can look up the answer during the conversation.</li></ol>''')
    LIC = L(f'<h2 id="licenca">Licença</h2><p>Os textos e as imagens originais do guia estão sob a licença <a rel="license noopener" href="{LICENCA}" target="_blank">Creative Commons Atribuição 4.0 Internacional (CC BY 4.0)</a>. Você pode copiar, compartilhar e adaptar o conteúdo para qualquer fim, inclusive comercial, desde que cite a fonte (o nome do guia e o link da página) e indique se fez alterações. A licença não cobre o material de terceiros citado ou linkado no guia, como as fontes, as capas de livros e os logotipos, que seguem os termos de seus próprios autores.</p>',
            f'<h2 id="license">License</h2><p>The guide\'s original texts and images are licensed under <a rel="license noopener" href="{LICENCA}" target="_blank">Creative Commons Attribution 4.0 International (CC BY 4.0)</a>. You may copy, share and adapt the content for any purpose, including commercially, as long as you credit the source (the guide\'s name and the page link) and indicate if you made changes. The license does not cover third-party material quoted or linked in the guide, such as sources, book covers and logos, which remain under their own authors\' terms.</p>')
    # Seções em três grupos, com índice lateral (2026-11-21). Os ids em português ficam nos dois sites, para os links antigos (#como-usar, #licenca) continuarem valendo.
    T = {'projeto': ('<p>O Guia de Argumentação Pelos Animais foi lançado em novembro de 2026 pelo ativista Julio Cesar Prava. O objetivo é mapear todos os argumentos usados para justificar a exploração animal e o especismo, e ajudar veganos e não veganos a melhorar o debate: conhecer a versão mais forte de cada objeção, onde ela falha, o que ela acerta e para onde a conversa costuma ir depois.</p>', '<p>The guide was launched in November 2026 by the activist Julio Cesar Prava. Its aim is to map every argument used to justify animal exploitation and speciesism, and to help vegans and non-vegans improve the debate: to know the strongest version of each objection, where it fails, what it gets right and where the conversation usually goes next.</p>'), 'abordagem': ('<p>O guia segue a tradição da filosofia analítica e, em epistemologia, a epistemologia analítica contemporânea, falibilista e de orientação naturalista: busca clareza nos conceitos, argumentos válidos e premissas apoiadas em evidência; trata o conhecimento como revisável; procura ajustar a confiança em cada crença à força da evidência; e, nas questões de fato, como a senciência, a saúde ou o ambiente, apoia-se nas ciências e no consenso de quem as estuda. O naturalismo aqui é moderado: a filosofia trabalha em continuidade com as ciências, sem abrir mão de avaliar o que conta como boa razão, como fazem a lógica e a ética. A ética que o orienta é baseada na senciência, o <a href="https://pt.wikipedia.org/wiki/Sencientismo" target="_blank" rel="noopener">sencientismo</a>: importa moralmente quem pode ter experiências boas ou ruins, seja qual for a espécie. O guia também mostra que ideias como razão e justiça não devem ser instrumentalizadas em benefício próprio. E o falibilismo é também um dos valores do guia: qualquer resposta aqui pode estar errada ou incompleta, por isso as fontes ficam à vista, as objeções são apresentadas na sua versão mais forte e as correções são bem-vindas.</p><p>Os argumentos de saúde, ambiente e economia aparecem como correção de fatos, e não como justificativa moral: o guia segue a crítica de muitos ativistas ao uso de argumentos indiretos, que desviam do respeito aos animais (<a href="comece-aqui.html#indiretos">entenda</a>).</p>', '<p>The guide follows the tradition of analytic philosophy and, in epistemology, contemporary analytic epistemology, fallibilist and naturalistically oriented: it seeks clear concepts, valid arguments and premises backed by evidence; it treats knowledge as revisable; it tries to match its confidence in each belief to the strength of the evidence; and, on questions of fact, such as sentience, health or the environment, it relies on the sciences and on the consensus of those who study them. The naturalism here is moderate: philosophy works in continuity with the sciences without giving up the task of assessing what counts as a good reason, as logic and ethics do. The ethics guiding it is based on sentience, <a href="https://en.wikipedia.org/wiki/Sentientism" target="_blank" rel="noopener">sentientism</a>: whoever can have good or bad experiences matters morally, whatever their species. The guide also shows that ideas like reason and justice should not be bent to serve one\'s own interest. And fallibilism is also one of the guide\'s values: any answer here may be wrong or incomplete, which is why the sources are in plain view, objections are presented in their strongest version and corrections are welcome.</p><p>Health, environmental and economic arguments appear as corrections of fact, not as moral justification: the guide follows the criticism, voiced by many activists, of indirect arguments that steer away from respect for animals (<a href="comece-aqui.html#indiretos">learn why</a>).</p>'), 'fontes': ('<p>Afirmações empíricas precisam de fonte. Os links nas referências levam às fontes conferidas na redação. Quando uma tabela indica "fonte ainda não conferida", a referência existe, mas ainda não foi checada no original.</p>', '<p>Empirical claims need a source. The links in the references lead to the sources checked while writing. When a table says "source not yet checked", the reference exists but has not yet been verified against the original.</p><p>This English edition was translated from the Portuguese original and adapted for an international reader: where an example was specifically Brazilian, an international equivalent with a checked source was used, and Brazilian facts were kept where they are the evidence itself. Sources available only in Portuguese are marked.</p>'), 'tom': ('<p>O guia discute argumentos, não pessoas. Apresenta a versão mais forte de cada objeção e diz o que ela acerta, porque só assim a resposta vale alguma coisa. Quando compara a estrutura lógica de argumentos, não está equiparando vítimas nem sofrimentos históricos.</p>', '<p>The guide discusses arguments, not people. It presents the strongest version of each objection and says what it gets right, because only then is the answer worth anything. When it compares the logical structure of arguments, it is not equating victims or historical suffering.</p>'), 'contato': ('<p>Encontrou um erro, tem uma sugestão ou quer discutir um argumento? Mande uma mensagem direta para o criador do guia no Instagram: <a href="https://www.instagram.com/sencientista/" target="_blank" rel="noopener">@sencientista</a>. Correções acompanhadas de fonte são especialmente bem-vindas.</p>', '<p>Found a mistake, have a suggestion or want to discuss an argument? Send a direct message to the guide\'s creator on Instagram: <a href="https://www.instagram.com/sencientista/" target="_blank" rel="noopener">@sencientista</a>. Corrections that come with a source are especially welcome.</p>'), 'apoie': ('<p>A melhor forma de ajudar é fazer as boas respostas circularem. Compartilhe os capítulos, as respostas e as imagens do guia, leia as fontes antes de repetir um dado, e crie conteúdos honestos sobre os animais, que apresentem também o que o outro lado tem de mais forte.</p>', "<p>The best way to help is to get good answers circulating. Share the guide's chapters, answers and images, read the sources before repeating a figure, and create honest content about animals that also presents the strongest case on the other side.</p>"), 'privacidade': ('<p>Este site não pede cadastro e não usa cookies. Para contar visitas e saber quais páginas são mais lidas, usa o <a href="https://www.cloudflare.com/web-analytics/">Cloudflare Web Analytics</a>, que mede de forma agregada, sem cookies, sem identificar quem visita e sem rastrear ninguém entre sites. O site também carrega as fontes do Google Fonts e a barra de navegação da BiblioVerse.</p><p>O seu navegador guarda duas coisas, que ficam no seu aparelho: uma marca de que você já visitou o guia, para a animação de abertura não se repetir, e a lista de pessoas e aberturas que já apareceram no debate simulado, para não repeti-las. O site é hospedado no GitHub Pages, que registra o endereço IP de quem visita, por segurança.</p>', '<p>This site asks for no sign-up and sets no cookies. To count visits and see which pages are read most, it uses <a href="https://www.cloudflare.com/web-analytics/">Cloudflare Web Analytics</a>, which measures in aggregate, without cookies, without identifying visitors and without tracking anyone across sites. The site also loads fonts from Google Fonts and the BiblioVerse navigation bar.</p><p>Your browser keeps two things, which stay on your device: a marker that you have already visited the guide, so the opening animation does not repeat, and the list of people and opening arguments that have already come up in the simulated debate, so they are not repeated. The site is hosted on GitHub Pages, which logs visitors\' IP addresses for security purposes.</p><p>Read the guide in Portuguese at <a href="https://pelosanimais.biblioverse.org">pelosanimais.biblioverse.org</a>.</p>')}
    T = {k: L(*v) for k, v in T.items()}
    T['projeto'] = L('<p><strong>Toda objeção merece ser levada a sério e discutida honestamente.</strong></p>', '<p><strong>Every objection deserves to be taken seriously and discussed honestly.</strong></p>') + T['projeto']
    T['contem'] = CONTEM; T['como-usar'] = re.sub(r'^<h2[^>]*>[^<]*</h2>', '', USO); T['licenca'] = re.sub(r'^<h2[^>]*>[^<]*</h2>', '', LIC); T['apoie'] += doacao_html()
    T['privacidade'] += '<p>Parte da <a href="https://biblioverse.org">BiblioVerse</a>.</p>' if not EN else ''
    T['autor'] = autor_html()
    T['projetos'] = projetos_html()
    T['livro'] = livro_html()
    GRUPOS = [(L('O guia', 'The guide'), [('projeto', L('O projeto', 'The project')), ('contem', L('O que o guia contém', 'What the guide contains')), ('como-usar', L('Como usar o site', 'How to use the site'))] + ([('livro', L('O livro', 'The book'))] if livro_html() else [])),
              (L('Método', 'Method'), [('abordagem', L('A abordagem', 'The approach')), ('fontes', L('Sobre as fontes', 'About the sources')), ('tom', L('Sobre o tom', 'About the tone'))]),
              (L('O autor', 'The author'), [('autor', L('O autor', 'The author'))]),
              (L('Outros projetos', 'Other projects'), [('projetos', L('Outros projetos', 'Other projects'))]),
              (L('Uso e contato', 'Use and contact'), [('licenca', L('Licença', 'License')), ('apoie', L('Apoie', 'Support')), ('contato', L('Contato', 'Contact')), ('privacidade', L('Privacidade', 'Privacy'))])]
    # Grupo de um só tópico com o mesmo nome (O autor): vira seção própria, sem subtítulo repetido.
    # Cada grupo tem um id no h2 e o título dele no índice é clicável. Grupo de um só tópico com o mesmo nome
    # (O autor, Outros projetos) vira seção própria, sem subtítulo repetido.
    unico = lambda g, itens: len(itens) == 1 and itens[0][1] == g
    gid = lambda g, itens: itens[0][0] if unico(g, itens) else 'grupo-' + itens[0][0]
    nav = ''.join(f'<li><a class="ti" href="#{gid(g, itens)}">{g}</a>' + ('' if unico(g, itens) else '<ul>' + ''.join(f'<li><a href="#{i}">{t}</a></li>' for i, t in itens) + '</ul>') + '</li>' for g, itens in GRUPOS)
    texto = ''.join(f'<h2 class="grupo-sobre" id="{gid(g, itens)}">{g}</h2>' + (T[itens[0][0]] if unico(g, itens) else ''.join(f'<h3 id="{i}">{t}</h3>{T[i]}' for i, t in itens)) for g, itens in GRUPOS)
    corpo = cabeca('<a href="./">Início</a>', 'Sobre o guia', e(DESCRICAO)) + f'<div class="wrap lay"><nav class="indice" aria-label="{L("Nesta página", "On this page")}"><p class="ti">{L("Nesta página", "On this page")}</p><ul>{nav}</ul></nav><article class="artigo">{texto}</article></div>'
    page('sobre.html', 'Sobre o guia', L('O que é o guia, o que ele contém, o método, as fontes e o tom, quem é o autor e outros projetos dele sobre ética, política, ciência e proteínas alternativas.', 'What the guide is, what it contains, its method, sources and tone, who the author is and his other projects on ethics, politics, science and alternative proteins.'), corpo, 'sobre.html')

def pagina_biblioteca():
    """Livros e sites para aprender a argumentar pelos animais, um card por livro (dados em tools/biblioteca.py)."""
    tons = list(CORES.values())
    cards = ''
    for i, b in enumerate(sorted(biblioteca.LIVROS, key=lambda x: x['t'].casefold())):  # ordem alfabética
        meta = ' · '.join(x for x in (b['a'], str(b['ano']), b['ed']) if x)
        st = f'<p class="bib-st">{e(b["st"])}</p>' if b['st'] else ''
        cards += (f'<article class="bib-card" style="--c:{tons[i % len(tons)]}" data-foco="{b["foco"]}" data-lingua="{b["lingua"]}">'
                  f'<div class="bib-capa"><span class="bib-lingua">{b["lingua"]}</span><h3>{e(b["t"])}</h3>{st}</div>'
                  f'<div class="bib-corpo"><p class="bib-meta">{e(meta)}</p><p class="bib-foco">{e(biblioteca.FOCOS[b["foco"]])}</p><p>{e(b["d"])}</p>'
                  + (f'<a class="btn peq" href="{e(b["u"])}" {EXT}>{e(b["ul"])} ↗</a>' if b['u'] else '<span class="selo">Link em breve</span>') + '</div></article>')
    chips = ''.join(f'<button class="chip" type="button" data-g="foco" data-v="{v}" aria-pressed="{"true" if not v else "false"}">{e(t)}</button>' for v, t in [('', 'Todos')] + list(biblioteca.FOCOS.items()))
    chips += ''.join(f'<button class="chip" type="button" data-g="lingua" data-v="{v}" aria-pressed="{"true" if not v else "false"}">{t}</button>' for v, t in (('', 'Qualquer idioma'), ('PT', 'Em português'), ('EN', 'Em inglês'), ('ES', 'Em espanhol')))
    sites = ''.join(f'<a class="bib-site" href="{e(u)}" {EXT}><b>{e(n)}</b><span>{e(d)}</span></a>' for n, d, u in sorted(biblioteca.SITES, key=lambda x: 'senciênci' if 'wikiveg.com' in x[2] else x[0].casefold()))
    orgs = ''.join(f'<a class="bib-site" href="{e(u)}" {EXT}><b>{e(n)}</b><span>{e(d)}</span></a>' for n, d, u in sorted(biblioteca.ORGS, key=lambda x: x[0].casefold()))
    corpo = cabeca('<a href="./">Início</a>', 'Biblioteca', 'Livros para aprender a argumentar pelos animais: respostas às objeções mais comuns, os fundamentos éticos e a psicologia que sustenta o hábito de comer animais.') + f'''<section class="secao"><div class="wrap">
<div class="filtros bib-filtros">{chips}<span id="bib-n" aria-live="polite">{len(biblioteca.LIVROS)} {L("livros", "books")}</span></div>
<h2 class="so-leitor">{L("Livros", "Books")}</h2><div class="bib-grade">{cards}</div>
<h2 style="margin-top:40px">Sites e projetos</h2><div class="bib-sites">{sites}</div>
<h2 style="margin-top:40px">Organizações</h2><div class="bib-sites">{orgs}</div>
<p class="fino" style="margin-top:22px">A lista partiu da seleção da <a href="https://vegpedia.com/2024/07/24/livros-e-sites-para-aprender-a-argumentar-a-favor-dos-animais" {EXT}>Vegpedia</a> e foi completada com outros livros focados em rebater argumentos antiveganos e especistas. Cada título foi conferido em catálogo, editora ou resenha.</p>
</div></section>'''
    page('biblioteca.html', 'Biblioteca', L('Livros e sites para aprender a argumentar pelos animais e rebater argumentos antiveganos e especistas, em português e em inglês.', 'Books and websites for learning to argue for animals and answer anti-vegan and speciesist arguments, in English and Portuguese.'), corpo, 'biblioteca.html', 'CollectionPage')

GLOS_GUIA = {  # termo (em português, sem acento e em minúsculas) -> páginas do guia que o aprofundam
    'liberalismo': 'politicas/liberalismo.html', 'libertarianismo': 'politicas/libertarianismo.html', 'anarquismo': 'politicas/anarquismo.html', 'anarquismo verde': 'politicas/anarquismo.html',
    'socialismo': 'politicas/marxismo.html', 'utilitarismo': 'politicas/utilitarismo.html', 'utilitarismo classico': 'politicas/utilitarismo.html', 'contratualismo': 'politicas/contratualismo.html',
    'deontologia': 'politicas/deontologia.html', 'etica do cuidado': 'politicas/cuidado.html', 'etica das virtudes': 'politicas/virtudes.html', 'ecofeminismo': 'politicas/feminismo.html',
    'veganismo feminista': 'politicas/feminismo.html', 'altruismo eficaz': 'politicas/altruismo-eficaz.html', 'ambientalismo (moral)': 'politicas/ambientalismo.html', 'ecologismo': 'politicas/ambientalismo.html',
    'abordagem das capacidades': 'politicas/capacidades.html', 'comunitarismo': 'politicas/comunitarismo.html', 'neutralidade liberal': 'politicas/liberalismo.html',
    'posicao original e veu da ignorancia': 'politicas/contratualismo.html', 'direitos baseados em interesses (teoria do interesse)': 'politicas/liberalismo.html',
    'pragmatismo': 'politicas/pragmatismo.html', 'igualitarismo': 'politicas/igualitarismo.html', 'antiespecismo': 'alem/antiespecismo.html', 'especismo': 'alem/antiespecismo.html',
    'sencientismo': 'alem/antiespecismo.html', 'antropocentrismo': 'alem/antiespecismo.html', 'biocentrismo': 'alem/antiespecismo.html', 'ecocentrismo': 'alem/antiespecismo.html',
    'biologia do bem-estar': 'alem/animais-selvagens.html', 'senciencia em ia e sistemas digitais': 'alem/ia-e-robos.html', 'senciencia em robos': 'alem/ia-e-robos.html',
    'senciencia em vida extraterrestre': 'alem/extraterrestres.html', 'abolicionismo': 'alem/correntes-do-veganismo.html', 'veganismo abolicionista': 'alem/correntes-do-veganismo.html',
    'bem-estarismo': 'alem/correntes-do-veganismo.html', 'novo bem-estarismo (neo-welfarism)': 'alem/correntes-do-veganismo.html', 'veganismo pragmatico': 'alem/correntes-do-veganismo.html',
    'veganismo interseccional': 'alem/correntes-do-veganismo.html', 'interseccionalidade': 'alem/correntes-do-veganismo.html', 'veganismo baseado em evidencias (ou racionalista)': 'alem/correntes-do-veganismo.html', 'libertacao total': 'alem/correntes-do-veganismo.html',
    'antiveganismo': 'raciocinio.html', 'comoditizacao (ou comodificacao)': 'politicas/marxismo.html', 'pseudociencia': 'falacias.html',
    'falacias': 'falacias.html', 'vies': 'vieses.html',
    'casos-limite': 'familias/f.html', 'cenarios hipoteticos': 'familias/f.html',
    'egoismo (egocentrismo)': 'politicas/egoismo-objetivismo.html', 'altruismo': 'politicas/altruismo-eficaz.html', 'caridade': 'politicas/altruismo-eficaz.html',
    'longoprazismo': 'politicas/longoprazismo.html',
}
GLOS_GUIA_ROTULO = {'argumentos': ('Argumento no guia', 'Argument in the guide'), 'politicas': ('Objeção política ou ética', 'Political or ethical objection'), 'alem': ('Além do veganismo', 'Beyond veganism'), 'raciocinio.html': ('O raciocínio antivegano', 'The anti-vegan line of reasoning'),
                    'falacias.html': ('Falácias', 'Fallacies'), 'vieses.html': ('Vieses', 'Biases'), 'ruins': ('Pare de dizer', 'Stop saying'), 'familias': ('Família de argumentos', 'Argument family'), 'debate.html': ('Debate simulado', 'Simulated debate'), 'treino.html': ('Treino com cartões', 'Flashcard practice')}

GLOS_ARGS = {  # termo do glossário (sem acento, minúsculas) -> argumentos que tratam dele, além dos achados pelo título
    'agronegocio': ['J14', 'J13'], 'agropecuaria': ['J13', 'J14'], 'pecuaria': ['J13', 'J15'], 'industria da carne': ['J13', 'J15'],
    # quando o termo está aqui, só estes valem (a busca pelo título ligava termos genéricos a argumentos que não tratam deles)
    'argumento': [], 'biologia': [], 'liberdade': ['E2'], 'consumo': ['K4', 'K5'], 'vegetariano': ['J10', 'L29'],
}

GLOS_ARGS_SO = {'argumento', 'biologia', 'liberdade', 'consumo', 'vegetariano'}

def pagina_glossario():
    """Glossário em uma página só (dados em data/glossario.md e data/novos/glossario_extra.json, lidos por tools/glossario.py).
    Tem busca, filtro por tema, A–Z, remissivas entre verbetes, links para as páginas do guia que aprofundam o termo e DefinedTermSet para os buscadores."""
    import glossario, unicodedata
    if EN: glossario.traduz()
    norm = lambda t: unicodedata.normalize('NFD', t.lower()).encode('ascii', 'ignore').decode()
    inicial = lambda t: (unicodedata.normalize('NFD', t[0].upper()).encode('ascii', 'ignore').decode() or '#')
    secoes = dict(glossario.SECOES)
    GLOS_GUIA['escolha pessoal'] = f'argumentos/{SLUG_ARG["e1"]}.html'
    GLOS_GUIA['predacao'] = f'argumentos/{SLUG_ARG["n12"]}.html'
    GLOS_GUIA['parasitismo'] = f'argumentos/{SLUG_ARG["n13"]}.html'
    GLOS_GUIA['herbivorismo'] = f'argumentos/{SLUG_ARG["c2"]}.html'
    GLOS_GUIA['onivorismo'] = f'argumentos/{SLUG_ARG["c2"]}.html'
    GLOS_GUIA['insetivorismo'] = f'argumentos/{SLUG_ARG["h17"]}.html'
    GLOS_GUIA['necessidade'] = f'argumentos/{SLUG_ARG["g1"]}.html'
    GLOS_GUIA['dor'] = f'argumentos/{SLUG_ARG["a1"]}.html'
    GLOS_GUIA['nocicepcao'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['consciencia'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['senciencia'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['valencia'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['experiencia subjetiva'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['consciencia fenomenal'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['autoconsciencia'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['consciencia reflexiva'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['abstracao'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['sapiencia'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['inteligencia'] = 'alem/o-que-e-senciencia.html'
    GLOS_GUIA['apatia moral'] = 'alem/quando-a-logica-nao-basta.html'
    GLOS_GUIA['racionalizacao'] = 'alem/quando-a-logica-nao-basta.html'
    GLOS_GUIA['autoafirmacao'] = 'alem/quando-a-logica-nao-basta.html'
    GLOS_GUIA['autoengano'] = 'alem/quando-a-logica-nao-basta.html'
    GLOS_GUIA['antropocentrismo epistemico'] = f'argumentos/{SLUG_ARG["a7"]}.html'
    GLOS_GUIA['direitos negativos e positivos'] = f'argumentos/{SLUG_ARG["a21"]}.html'
    GLOS_GUIA['desamparo aprendido'] = f'argumentos/{SLUG_ARG["k1"]}.html'
    GLOS_GUIA['burnout ativista'] = f'argumentos/{SLUG_ARG["m8"]}.html'
    GLOS_GUIA['opiniao'] = f'argumentos/{SLUG_ARG["e5"]}.html'
    GLOS_GUIA['verdade'] = f'argumentos/{SLUG_ARG["e3"]}.html'
    GLOS_GUIA['fato'] = 'falacias.html'
    _v = next(x['c'] for x in RUINS if x.get('frase_pt', x['frase']).startswith('Se os humanos desaparecessem'))
    GLOS_GUIA['misantropia'] = f'ruins/{SLUG_RUIM[_v.lower()]}.html'
    _ruim = lambda inicio: f'ruins/{SLUG_RUIM[next(x["c"] for x in RUINS if x.get("frase_pt", x["frase"]).startswith(inicio)).lower()]}.html'
    GLOS_GUIA['pandemia'] = GLOS_GUIA['zoonose'] = _ruim('Ser vegano evita pandemias')
    GLOS_GUIA['saude unica (one health)'] = _ruim('Ser vegano evita pandemias')
    GLOS_GUIA['sadismo'] = _ruim('Quem come carne é psicopata')
    GLOS_GUIA['superbacteria'] = GLOS_GUIA['resistencia antimicrobiana'] = _ruim('As superbactérias vêm')
    _c = next(c for c, a in ARGS.items() if a.get('frase_pt', a['frase']).startswith(('Comparar pecuária', 'Comparing animal farming')))
    GLOS_GUIA['escravidao animal'] = GLOS_GUIA['holocausto animal'] = f'argumentos/{SLUG_ARG[_c.lower()]}.html'
    _c = next(c for c, a in ARGS.items() if a.get('frase_pt', a['frase']).startswith(('Veganismo é caro', 'Veganism is expensive')))
    GLOS_GUIA['subsidios'] = GLOS_GUIA['incentivo fiscal'] = GLOS_GUIA['externalidade'] = f'argumentos/{SLUG_ARG[_c.lower()]}.html'
    _arg = lambda *inicios: f'argumentos/{SLUG_ARG[next(c for c, a in ARGS.items() if a.get("frase_pt", a["frase"]).startswith(inicios)).lower()]}.html'
    GLOS_GUIA['lei'] = GLOS_GUIA['legislacao de protecao animal'] = _arg('É legal, a lei permite', "It's legal; the law allows it")
    GLOS_GUIA['direitos animais'] = _arg('Animais não são pessoas', "Animals aren't persons")
    GLOS_GUIA['vegano especista'] = _arg('Veganos também são especistas', 'Vegans are speciesists too')
    GLOS_GUIA['natureba (naturebismo)'] = _arg('Vegano é tudo hippie', 'Vegans are all hippies')
    GLOS_GUIA['ecologia profunda'] = 'politicas/ambientalismo.html'
    GLOS_GUIA['jusnaturalismo (direito natural)'] = 'politicas/lei-natural.html'
    GLOS_GUIA['tokenizacao'] = _arg('Povos indígenas e tradicionais', 'Indigenous and traditional peoples')
    GLOS_GUIA['indignacao seletiva'] = _arg('O sacrifício de animais em rituais', 'Animal sacrifice in religious rituals')
    GLOS_GUIA['relativismo moral'] = GLOS_GUIA['relativismo cultural'] = _arg('A moral é relativa', 'Morality is relative')
    GLOS_GUIA['educacao positiva'] = _arg('A coleira de choque', 'A shock collar')
    GLOS_GUIA['conhecimento procedural'] = 'debate.html'
    GLOS_GUIA['extremismo'] = GLOS_GUIA['radicalismo'] = _arg('Ativistas veganos são radicais', 'Vegan activists are radicals')
    GLOS_GUIA['aprendizagem superficial'] = GLOS_GUIA['aprendizagem profunda'] = 'treino.html'
    GLOS_GUIA['especialista'] = 'falacias.html#' + L('apelo-a-autoridade', 'appeal-to-authority')
    GLOS_GUIA['nutricao animal'] = _arg('Dar comida vegana para cachorro', 'Feeding a dog or cat vegan food')
    GLOS_GUIA['psicologia animal'] = f'argumentos/{SLUG_ARG["a1"]}.html'
    GLOS_GUIA['filosofia da mente'] = f'argumentos/{SLUG_ARG["a1"]}.html'
    # junta verbetes repetidos (mesmo termo em duas seções): ficam com a definição mais completa e aparecem nos dois temas
    vs = []
    for v in glossario.VERBETES:
        outro = next((x for x in vs if x['pt'].lower() == v['pt'].lower()), None)
        if outro:
            outro['secs'].append(v['sec'])
            if len(v['def']) > len(outro['def']): outro['def'], outro['com'], outro['links'] = v['def'], v['com'], v['links'] or outro['links']
        else: vs.append(dict(v, secs=[v['sec']]))
    usados = set()
    for v in vs:
        sl = slug(v['termo']) or 'termo'
        while sl in usados: sl += '-2'
        usados.add(sl); v['slug'] = sl
    # remissivas: termos citados nas definições viram links (até 4 por verbete, só a primeira ocorrência, termos de 6 letras ou mais)
    alvos = sorted((v for v in vs if len(v['termo']) >= 6 and '(' not in v['termo'] and '/' not in v['termo']), key=lambda v: -len(v['termo']))
    padrao = re.compile(r'(?<![\w-])(' + '|'.join(re.escape(v['termo']) for v in alvos) + r')(?![\w-])', re.I) if alvos else None
    por_termo = {v['termo'].lower(): v for v in vs}
    em = lambda t: re.sub(r'\*([^*]+)\*', r'<em>\1</em>', e(t))
    def liga_termos(texto, proprio):
        if not padrao: return em(texto)
        out, pos, feitos, n = '', 0, set(), 0
        italicos = [x.span() for x in re.finditer(r'\*[^*]+\*', texto)]  # não liga termos dentro de títulos em itálico
        for m in padrao.finditer(texto):
            v = por_termo[m[1].lower()]
            if v is proprio or v['slug'] in feitos or n >= 4 or any(a < m.start() < b for a, b in italicos): continue
            out += em(texto[pos:m.start()]) + f'<a class="glos-ref" href="#{v["slug"]}">{e(m[1])}</a>'
            pos = m.end(); feitos.add(v['slug']); n += 1
        return out + em(texto[pos:])
    # páginas do guia: mapa fixo (GLOS_GUIA) e, para vieses e falácias, correspondência pelo nome
    ancoras_v = {slug(i['n']) for i in VIESES}; ancoras_f = {slug(i['n']) for i in FALACIAS}
    # argumentos cujo título contém o termo (só quando são até 3, para não ligar termos genéricos), mais o mapa GLOS_ARGS
    _titulos_pt = [(c, norm(a.get('frase_pt', a['frase']))) for c, a in ARGS.items()]
    def args_do_termo(v):
        t = norm(v['pt'])
        cods = list(GLOS_ARGS.get(t, []))
        base = re.sub(r'\s*\(.*?\)', '', t).strip()
        if len(base) >= 5 and t not in GLOS_ARGS_SO:
            pad = re.compile(r'(?<![a-z])' + re.escape(base) + r's?(?![a-z])')
            achados = [c for c, f in _titulos_pt if pad.search(f)]
            if len(achados) <= 3: cods += [c for c in achados if c not in cods]
        return cods[:4]
    def guia(v):
        t = norm(v['pt']); os_ = []
        alvo = GLOS_GUIA.get(t)
        if alvo:
            ch = alvo.split('/')[0] if '/' in alvo else alvo.split('#')[0]
            rot = GLOS_GUIA_ROTULO.get(ch, ('No guia', 'In the guide'))[1 if EN else 0]
            os_.append((rot, alvo))
        base = re.sub(r'\s*\(.*?\)', '', v['pt']).strip()
        for dic, pag, ancoras in ((en.VIESES, 'vieses', ancoras_v), (en.FALACIAS, 'falacias', ancoras_f)):
            for nome, val in dic.items():
                if norm(re.sub(r'\s*\(.*?\)', '', nome)) == norm(base):
                    sl = slug(val[0] if EN else nome)
                    if sl in ancoras: os_.append((L('Vieses', 'Biases') if pag == 'vieses' else L('Falácias', 'Fallacies'), f'{pag}.html#{sl}'))
        ja = {u for _, u in os_}
        for c in args_do_termo(v):
            u = f'argumentos/{SLUG_ARG[c.lower()]}.html'
            if u not in ja: os_.append((f'{c} · ' + ARGS[c]['frase'].rstrip('.'), u)); ja.add(u)
        return os_
    # complementos (tipo, sinônimos, antônimos, veja também, exemplo): data/novos/glos_meta.json, por termo em português
    caminho_meta = os.path.join(ROOT, 'data', 'novos', 'glos_meta.json')
    META = json.load(open(caminho_meta, encoding='utf-8')) if os.path.exists(caminho_meta) else {}
    por_pt = {w['pt']: w for w in vs}
    por_nome = {norm(w['termo']): w for w in vs}
    def separa_veja(com, proprio):
        # o "Veja X, Y e Z." do fim do comentário vira a lista "Veja também"
        m = re.search(r'\s*(?:Veja|See) ([^.]+)\.\s*$', com or '')
        if not m: return com, []
        ach = []
        for parte in re.split(r',\s*', m[1]):
            w = por_nome.get(norm(parte.strip()))
            if w: ach.append(w); continue
            # "X e Y" no fim da lista; nomes com "e" no meio (ex.: "Animais altriciais e precociais") já casaram acima
            pedacos = re.split(r'\s+(?:e|and)\s+', parte)
            for i in range(1, len(pedacos)):
                a, b = ' e '.join(pedacos[:i]) if not EN else ' and '.join(pedacos[:i]), (' e ' if not EN else ' and ').join(pedacos[i:])
                if por_nome.get(norm(a.strip())) and por_nome.get(norm(b.strip())):
                    ach += [por_nome[norm(a.strip())], por_nome[norm(b.strip())]]; break
            else: ach.append(None)
        if not all(ach): return com, [w for w in ach if w and w is not proprio]
        return com[:m.start()].rstrip(), [w for w in ach if w is not proprio]
    itens, letras = '', []
    for v in vs:
        l = inicial(v['termo'])
        if l not in letras:
            if letras: itens += '</div>'
            letras.append(l); itens += f'<div class="glos-letra" id="letra-{l}"><h2>{l}<a class="glos-topo" href="#glos-az" title="{L("Voltar ao A–Z", "Back to A–Z")}">↑ A–Z</a></h2>'
        links = ''.join(f'<li><a href="{e(u)}" {EXT}>{e(re.sub(r"^https?://(www\.)?", "", u).split("/")[0])}</a></li>' for u in v['links'])
        noguia = ''.join(f'<a class="glos-guia" href="{u}">{e(r)} →</a>' for r, u in guia(v))
        temas = ' · '.join(e(secoes[x]) for x in v['secs'])
        m = META.get(v['pt'], {})
        com, veja = separa_veja(v['com'], v)
        for t in m.get('veja', []):
            w = por_pt.get(t)
            if w and w is not v and w not in veja: veja.append(w)
        tipo = m.get('tipo_en' if EN else 'tipo', '')
        sin, ant, ex = m.get('sin_en' if EN else 'sin', []), m.get('ant_en' if EN else 'ant', []), m.get('ex_en' if EN else 'ex', '')
        linhas = ''.join(f'<div><dt>{r}</dt><dd' + (' class="glos-ex"' if r in ('Exemplo aplicado', 'Example') else '') + f'>{x}</dd></div>' for r, x in (
            (L('Sinônimos e usos análogos', 'Synonyms and related uses'), e(', '.join(sin))), (L('Antônimos', 'Antonyms'), e(', '.join(ant))),
            (L('Veja também', 'See also'), ', '.join(f'<a class="glos-ref" href="#{w["slug"]}">{e(w["termo"])}</a>' for w in veja[:6])),
            (L('Exemplo aplicado', 'Example'), e(ex))) if x)
        itens += (f'<article class="glos-item" id="{v["slug"]}" data-sec="{" ".join(str(x) for x in v["secs"])}"><h3><a href="#{v["slug"]}">{e(v["termo"])}</a></h3>'
                  + f'<p class="glos-sec">' + (f'<span class="glos-tipo">{e(tipo)}</span> · ' if tipo else '') + f'{temas}</p><p class="glos-def">{liga_termos(v["def"][:1].upper() + v["def"][1:], v)}</p>'
                  + (f'<p class="glos-com">{liga_termos(com, v)}</p>' if com else '')
                  + (f'<details class="glos-mais"><summary>{L("Sinônimos, exemplo e termos relacionados", "Synonyms, example and related terms")}</summary><dl>{linhas}</dl></details>' if linhas else '')
                  + (f'<ul class="glos-links">{links}</ul>' if links else '') + (f'<p class="glos-no-guia">{noguia}</p>' if noguia else '') + '</article>')
    itens += '</div>'
    cont = collections.Counter(x for v in vs for x in v['secs'])
    opt = lambda n, t: f'<option value="{n}">{e(t)} ({cont[n]})</option>'
    ops = (f'<optgroup label="{L("Conceitos, teorias e práticas", "Concepts, theories and practices")}">' + ''.join(opt(n, t) for n, t in glossario.SECOES if n not in (9, 10)) + '</optgroup>'
           + f'<optgroup label="{L("Ingredientes e produtos", "Ingredients and products")}">' + ''.join(opt(n, t) for n, t in glossario.SECOES if n in (9, 10)) + '</optgroup>')
    az = ''.join(f'<a href="#letra-{l}">{l}</a>' for l in letras)
    ld = json.dumps({'@context': 'https://schema.org', '@type': 'DefinedTermSet', 'name': L('Glossário de ética animal e veganismo', 'Glossary of animal ethics and veganism'), 'inLanguage': 'en' if EN else 'pt-BR',
                     'url': f'{SITE}/{"glossary" if EN else "glossario"}.html', 'hasDefinedTerm': [{'@type': 'DefinedTerm', 'name': v['termo'], 'url': f'{SITE}/{"glossary" if EN else "glossario"}.html#{v["slug"]}'} for v in vs]},
                    ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    corpo = cabeca('<a href="./">Início</a>', L('Glossário', 'Glossary'), L(f'{len(vs)} termos da ética animal, do veganismo e do debate sobre a exploração dos animais, em ordem alfabética. Procure pelo termo ou filtre por tema.', f'{len(vs)} terms from animal ethics, veganism and the debate on animal exploitation, in alphabetical order. Search for a term or filter by topic.'), f'<p class="lede glos-lede2">{L("Depois da definição, que é descritiva e imparcial, a maioria dos verbetes traz um comentário crítico do ponto de vista vegano e antiespecista, marcado com uma barra amarela.", "After the definition, which is descriptive and impartial, most entries have a critical comment from a vegan and antispeciesist point of view, marked with a yellow bar.")}</p>') + f"""<section class="secao"><div class="wrap estreito">
<details class="glos-como"><summary>{L("Como ler este glossário", "How to read this glossary")}</summary>
<div class="glos-como-corpo"><p class="glos-como-ex"><strong>{L("Termo", "Term")}</strong> <span>{L("tipo · área de domínio", "type · subject area")}</span></p>
<ol><li>{L("<strong>Definição:</strong> texto imparcial, objetivo e descritivo sobre a palavra.", "<strong>Definition:</strong> an impartial, objective and descriptive text about the word.")}</li>
<li>{L("<strong>Comentário crítico</strong>, com a barra amarela: o que o termo significa para os animais, do ponto de vista vegano e antiespecista.", "<strong>Critical comment</strong>, with the yellow bar: what the term means for animals, from a vegan and antispeciesist point of view.")}</li>
<li>{L("<strong>Sinônimos, exemplo e termos relacionados</strong>, num bloco que se abre com um toque: sinônimos e usos análogos, antônimos, termos para ver também e um exemplo aplicado, uma frase plausível que mostra o termo em uso.", "<strong>Synonyms, example and related terms</strong>, in a block that opens with a tap: synonyms and related uses, antonyms, terms to see also and an applied example, a plausible sentence showing the term in use.")}</li>
<li>{L("Quando existe, um link leva à página do guia que aprofunda o assunto.", "Where one exists, a link leads to the page of the guide that goes deeper into the subject.")}</li></ol></div></details>
<div class="filtros glos-filtros"><input id="gq" type="search" placeholder="{L("Procurar um termo ou uma ideia", "Search for a term or an idea")}" aria-label="{L("Procurar no glossário", "Search the glossary")}" autocomplete="off"/><label class="so-leitor" for="gs">{L("Tema", "Topic")}</label><select id="gs" class="sel"><option value="">{L("Todos os temas", "All topics")}</option>{ops}</select><span id="gn" aria-live="polite">{len(vs)} {L("termos", "terms")}</span></div>
<nav class="glos-az" id="glos-az" aria-label="{L("Ir para a letra", "Jump to letter")}">{az}</nav>
<div id="glos">{itens}</div>
<p id="gvazio" class="fino" hidden>{L("Nenhum termo encontrado. Tente outra palavra ou escolha 'Todos os temas'.", "No terms found. Try another word or choose 'All topics'.")}</p>

</div></section>
<script type="application/ld+json">{ld}</script>
<script>(function(){{var q=document.getElementById("gq"),s=document.getElementById("gs"),n=document.getElementById("gn"),v=document.getElementById("gvazio"),G=document.getElementById("glos");
var itens=[].slice.call(document.querySelectorAll(".glos-item")),letras=[].slice.call(document.querySelectorAll(".glos-letra")),az=[].slice.call(document.querySelectorAll(".glos-az a"));
function norm(t){{return t.toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g,"")}}
function tx(i,sel){{return [].map.call(i.querySelectorAll(sel),function(x){{return x.textContent}}).join(" ")}}
var dados=null;function le(){{if(!dados)dados=itens.map(function(i){{var com=tx(i,".glos-com"),m=com.match(/(?:^|[.!?] )((?:Veja|See) [^]*)$/),veja=m?m[1]:"";if(m)com=com.slice(0,com.length-veja.length);
return {{el:i,pai:i.parentNode,tit:norm(tx(i,"h3")),txt:norm(tx(i,".glos-def")+" "+com+" "+tx(i,".glos-mais dd")),rel:norm(veja+" "+tx(i,".glos-links")+" "+tx(i,".glos-no-guia")+" "+tx(i,".glos-sec"))}}}})}}
var res=document.createElement("div");res.id="glos-res";res.hidden=true;G.parentNode.insertBefore(res,G);
var ROT=["{L("No título", "In the title")}","{L("No texto", "In the text")}","{L("Relacionados", "Related")}"];
function nivel(d,t){{if(d.tit.indexOf(t)>-1){{return d.tit===t?0:d.tit.indexOf(t)===0?1:(" "+d.tit).indexOf(" "+t)>-1?2:3}}if(d.txt.indexOf(t)>-1)return 10;if(d.rel.indexOf(t)>-1)return 20;return -1}}
function filtra(){{le();var t=norm(q.value.trim()),sec=s.value,c=0,ach=[];
dados.forEach(function(d,k){{var ok=!sec||(" "+d.el.dataset.sec+" ").indexOf(" "+sec+" ")>-1,nv=t?nivel(d,t):0;if(nv<0)ok=false;d.el.hidden=!ok;if(ok){{c++;ach.push([nv,k,d])}}}});
if(t){{ach.sort(function(a,b){{return a[0]-b[0]||a[1]-b[1]}});res.innerHTML="";var g=-1;
ach.forEach(function(a){{var gr=a[0]<10?0:a[0]<20?1:2;if(gr!==g){{g=gr;var h=document.createElement("h2");h.className="glos-grupo";h.textContent=ROT[gr];res.appendChild(h)}}res.appendChild(a[2].el)}});
res.hidden=false;G.hidden=true;az.forEach(function(a){{a.classList.add("off")}})}}
else{{dados.forEach(function(d){{d.pai.appendChild(d.el)}});res.hidden=true;G.hidden=false;
letras.forEach(function(l,k){{var tem=!!l.querySelector(".glos-item:not([hidden])");l.hidden=!tem;az[k].classList.toggle("off",!tem)}})}}
n.textContent=c+(c===1?" {L("termo", "term")}":" {L("termos", "terms")}");v.hidden=c>0}}
q.addEventListener("input",filtra);s.addEventListener("change",filtra);
try{{var p=new URLSearchParams(location.search);if(p.get("q")){{q.value=p.get("q");filtra()}}}}catch(e){{}}
function irPara(){{var id=location.hash.slice(1),el=id&&document.getElementById(id);if(el&&(el.hidden||!G.contains(el))){{q.value="";s.value="";filtra();el.scrollIntoView()}}}}
window.addEventListener("hashchange",irPara);irPara();
}})();</script>"""
    page('glossario.html', L('Glossário', 'Glossary'), L(f'Glossário com {len(vs)} termos da ética animal, do veganismo e do antiespecismo, com busca e filtro por tema.', f'Glossary of {len(vs)} terms from animal ethics, veganism and antispeciesism, with search and a topic filter.'), corpo, 'glossario.html', 'CollectionPage')
    for v in vs: BUSCA.append(dict(t=v['termo'], s=L('Glossário: ', 'Glossary: ') + v['def'][:150], u=f'glossario.html#{v["slug"]}', k=secoes[v['secs'][0]]))

def nao_achou():
    corpo = cabeca('<a href="./">Início</a>', 'Página não encontrada', 'Tente a busca ou volte para a lista de argumentos.') + '<section class="secao"><div class="wrap"><a class="btn" href="index.html#argumentos">Ver os argumentos</a></div></section>'
    page('404.html', 'Página não encontrada', L('A página que você procurou não existe. Use a busca ou volte para a lista de argumentos do guia.', "The page you were looking for doesn't exist. Use the search or go back to the guide's list of arguments."), corpo)

# ---------- índice de vieses completo ----------
# Os 16 vieses do catálogo, mais os que os capítulos usam nas tabelas "Vieses". Cada entrada: nome, definição, outros nomes usados nos capítulos.
VIESES_EXTRA = [
    ('Racionalização pelos 4Ns', 'Justificar o consumo de animais dizendo que é natural, normal, necessário e gostoso (Piazza e colegas, 2015).', []),
    ('Busca de hipocrisia', 'Procurar uma incoerência em quem defende uma ideia para não precisar examinar a ideia.', []),
    ('Negação de mente', 'Atribuir menos mente e menos capacidade de sofrer aos animais que comemos.', ['Negação motivada de mente']),
    ('Depreciação de quem faz o bem', 'Diminuir quem age por razões morais, porque sua conduta é sentida como uma acusação.', []),
    ('Desvalorização reativa', 'Rejeitar uma proposta porque veio do lado adversário.', []),
    ('Efeito do mensageiro', 'Avaliar a mensagem por quem a diz, e não pelo que diz.', ['Ataque ao mensageiro']),
    ('Efeito manada e conformidade social', 'Adotar um hábito ou uma ideia porque muita gente em volta adota.', ['Efeito manada', 'Conformidade social']),
    ('Ignorância pluralista', 'Muitos discordam em privado, mas acham que todos os outros concordam.', []),
    ('Efeito do padrão', 'Ficar com a opção que já vem pronta, como o prato com carne.', ['Neutralidade aparente da norma']),
    ('Efeito da verdade ilusória e da mera exposição', 'O que se ouve muitas vezes parece verdadeiro, e o que é familiar parece melhor.', ['Efeito da verdade ilusória', 'Familiaridade']),
    ('Viés de omissão e viés do perpetrador', 'Julgar menos grave o dano que não causamos com as próprias mãos, ou que resulta de deixar de agir.', ['Viés de omissão', 'Viés do perpetrador']),
    ('Viés de intenção', 'Reagir com mais força a um dano quando alguém o causou de propósito do que a um dano igual que vem de causas sem culpado.', []),
    ('Viés teleológico e detecção de agente', 'Ver propósito e intenção na natureza: os animais "existiriam para" algo.', []),
    ('Ameaça simbólica', 'Ver um grupo como ameaça aos valores, às normas e ao modo de vida da maioria, e não a bens ou à segurança.', []),
    ('Desaparecimento da compaixão', 'Quanto mais vítimas, menos se sente por cada uma; uma vítima identificável comove mais que milhões.', ['Vítima identificável']),
    ('Aversão à perda e efeito dotação', 'Perder o que se tem pesa mais do que ganhar algo equivalente.', ['Aversão à perda']),
    ('Custo irrecuperável e justificação do esforço', 'Continuar porque já se investiu muito, e não porque vale a pena.', []),
    ('Retrospecção rosada', 'Lembrar o passado como melhor do que foi.', []),
    ('Excesso de confiança (Dunning-Kruger)', 'Quem sabe pouco sobre um tema tende a superestimar o que sabe.', []),
    ('Realismo ingênuo e ponto cego do viés', 'Achar que vemos o mundo como ele é e que só os outros são enviesados.', []),
    ('Pensamento antropocêntrico', 'Usar o humano como medida de tudo, inclusive do que conta como sentir.', ['Antropocentrismo']),
    ('Viés do natural', 'O que parece natural é avaliado como melhor e mais seguro.', []),
    ('Viés de disponibilidade', 'Julgar pela lembrança mais fácil, como o caso de um conhecido, e não pelos dados.', ['Heurística de disponibilidade', 'Heurística da disponibilidade']),
    ('Viés de autoridade', 'Aceitar uma afirmação pelo prestígio de quem a faz.', []),
    ('Viés do presente', 'Dar peso demais ao agora e de menos às consequências futuras.', ['Desconto do futuro', 'Desconto temporal']),
    ('Efeito halo', 'Uma qualidade boa, como "local" ou "orgânico", contamina o julgamento de todo o resto.', []),
    ('Orientação à dominância social', 'Preferir hierarquias entre grupos, inclusive entre espécies.', []),
    ('Essencialismo psicológico', 'Achar que cada tipo de ser tem uma essência fixa que define seu lugar.', []),
    ('Masculinidade e carne', 'Associar comer carne à virilidade, o que torna a mudança uma ameaça à identidade.', []),
    ('Estereótipo', 'Julgar alguém por uma imagem simplificada do grupo a que pertence.', ['Estereótipo e preconceito']),
    ('Dissociação e eufemismo', 'Separar o animal da comida, inclusive pelas palavras usadas.', ['Dissociação', 'Eufemismo e linguagem']),
    ('Falso consenso', 'Superestimar quantas pessoas pensam como nós.', []),
    ('Neofobia alimentar', 'Desconfiar de alimentos desconhecidos.', []),
    ('Efeito nocebo', 'A expectativa de que algo fará mal produz sintomas reais.', []),
    ('Viés de saliência', 'Dar peso ao que chama atenção, como a distância percorrida, e não ao que mais pesa.', []),
    ('Viés do meio-termo', 'Achar que a posição do meio é sempre a mais sensata.', []),
    ('Lacuna de empatia', 'Sentir menos empatia por um animal quanto mais distante ele é de nós na evolução.', []),
    ('Tamanhismo', 'Dar menos importância a um animal por ele ser pequeno.', []),
    ('Inteligentismo', 'Dar menos importância a um animal por ele ser considerado pouco inteligente.', []),
    ('Substratismo', 'Dar menos importância a um ser por causa do material de que ele é feito, como no caso de seres não orgânicos.', ['Carbonismo']),
    ('Viés de proporção', 'Julgar uma ajuda pela fração do problema que ela resolve, e não pelo número de indivíduos ajudados.', []),
    ('Hipótese do mundo justo', 'Acreditar que o mundo é justo e que, por isso, quem sofre recebe o que lhe cabe.', []),
    ('Negligência da probabilidade', 'Decidir sob incerteza sem pesar a probabilidade, tratando um risco como certo ou como inexistente.', []),
    ('Efeito de ambiguidade', 'Evitar opções cuja chance de dar certo é desconhecida, mesmo quando podem ser as melhores.', ['Aversão à ambiguidade']),
    ('Viés de avaliabilidade', 'Dar mais peso ao que é fácil de medir do que ao que mais importa.', ['Viés de avaliação']),
    ('Negligência da duração', 'Avaliar uma experiência pelos momentos marcantes e pelo fim, sem contar quanto tempo ela durou.', []),
    ('Viés pró-inovação', 'Superestimar o que uma inovação vai resolver e não ver seus limites.', []),
    ('Digitalização de crenças', 'Tratar uma probabilidade como se fosse zero ou um, em vez de levar a incerteza em conta.', []),
    ('Perseverança da crença', 'Manter uma crença mesmo depois de conhecer evidências contra ela.', ['Viés do conservadorismo', 'Conservadorismo das crenças', 'Reflexo de Semmelweis']),
    ('Efeito de influência contínua', 'Uma informação já corrigida continua a influenciar o que a pessoa pensa.', []),
    ('Viés de soma zero', 'Ver uma situação como disputa em que o ganho de um é a perda de outro, mesmo quando não é.', []),
    ('Cascata de disponibilidade', 'Uma ideia ganha crédito por ser muito repetida em público, e quanto mais crédito ganha, mais é repetida.', []),
    ('Correlação ilusória', 'Ver ligação entre duas coisas que só aconteceram juntas.', []),
    ('Efeito de enquadramento', 'A mesma informação leva a julgamentos diferentes conforme o modo como é apresentada.', []),
    ('Ilusão de profundidade explicativa', 'Achar que se entende como algo funciona bem melhor do que de fato se entende.', []),
]
ALIAS_CAT = {'Dissonância cognitiva (paradoxo da carne)': ['Paradoxo da carne', 'Dissonância cognitiva'], 'Viés de grupo (ingroup)': ['Viés de grupo', 'Identidade de grupo'],
             'Viés de otimismo e excepcionalismo': ['Viés de otimismo'], 'Heurística do afeto': ['Heurística afetiva'], 'Reatância psicológica': [], 'Viés do status quo': ['Viés de status quo'],
             'Cognição protetora da identidade': [], 'Insensibilidade à escala': [], 'Licença moral': [], 'Difusão de responsabilidade': [], 'Ignorância deliberada': []}

def completa_vieses():
    """Junta ao índice os vieses que aparecem nas tabelas dos capítulos, com os códigos de onde aparecem."""
    nomes_cap = {}
    for c in CAPS_PT:
        if c not in ARGS: continue
        for t in secao_cap(c, 9, CAPS_PT):
            if t.tag != 'table': continue
            for r in t.findall('row')[1:]:
                cel = r.findall('cell')
                if cel: nomes_cap.setdefault(re.sub(r'\s+', ' ', texto(cel[0])).strip().lower(), set()).add(c)
    def onde(*nomes):
        s = set()
        for n in nomes: s |= nomes_cap.get(n.lower(), set())
        return s
    for v in VIESES:
        extra = onde(v['n'], *ALIAS_CAT.get(v['n'], []))
        v['cods'] = [c for c in ORDEM if c in set(v['cods']) | extra]
    for n, d, apelidos in VIESES_EXTRA:
        cods = [c for c in ORDEM if c in onde(n, *apelidos)]
        if cods: VIESES.append(dict(n=n, d=d, aparece='', cods=cods))
completa_vieses()
# Cada falácia e viés guarda o nome em português ('pt'), que identifica os textos da sua página (tools/erros_textos.py).
import erros_textos as ERROS_T
for _f in FALACIAS + VIESES:
    _f['pt'] = _f['n']
    _f['cods'] = [c for c in _f['cods'] if c not in ERROS_T.REMOVER.get(_f['n'], [])]
if EN: en.aplica(globals())
# Frases dos argumentos sem ponto final, para a lista ficar uniforme (reticências, ? e ! continuam)
for _a in ARGS.values(): _a['frase'] = re.sub(r'(?<!\.)\.$', '', _a['frase'].strip())

# ---------- montagem ----------
inicio(); comece(); familias(); tipos_exploracao(); mapa(); raciocinio(); sobre(); nao_achou(); pagina_biblioteca(); pagina_glossario(); paginas_ruins(); paginas_alem(); paginas_politicas(); pagina_debate(); treino()
indice_erro('falacias.html', L('Falácias', 'Fallacies'), 'Falácia', L(f'{len(FALACIAS)} erros de lógica que explicam boa parte do catálogo. Clique em um código para ver como a falácia aparece no argumento.', f'{len(FALACIAS)} logical errors that explain much of the catalogue. Click a code to see how the fallacy shows up in the argument.'), FALACIAS, 'Em uma frase')
indice_erro('vieses.html', L('Vieses', 'Biases'), 'Viés', L(f'{len(VIESES)} mecanismos psicológicos que tornam esses argumentos convincentes, mesmo quando não se sustentam.', f'{len(VIESES)} psychological mechanisms that make these arguments convincing, even when they do not hold up.'), VIESES, 'Mecanismo')
paginas_erros()
for i, c in enumerate(ORDEM):
    ant = ORDEM[i - 1] if i else None
    prox = ORDEM[i + 1] if i + 1 < len(ORDEM) else None
    if c in CAPS: pagina_capitulo(c, ant, prox)
    else: pagina_verbete(c, ant, prox)
    a = ARGS[c]; BUSCA.append(dict(t=f'{c}. {a["frase"]}', s=a['falha'], u=f'argumentos/{a["slug"]}.html', k=' '.join(a['formas']) + ' ' + FAMILIAS[a['fam']]['nome'], a=2))
for r in RUINS: BUSCA.append(dict(t=f'{r["c"]}. {r["frase"]}', s='Argumento ruim de veganos: ' + r['por'][0], u=f'ruins/{r["c"].lower()}.html', k=TIPOS[r['tipo']][0] + ' ' + ' '.join(r.get('formas', [])), a=1))
for p in alem.PAGINAS: BUSCA.append(dict(t=p['t'], s='Além do veganismo: ' + p['res'], u=f'alem/{p["s"]}.html', k=''))
for t in politicas.TEORIAS: BUSCA.append(dict(t=f'{t["t"]}: {t["frase"]}', s='Objeção política ou ética: ' + t['principio'], u=f'politicas/{t["s"]}.html', k="política ética teoria", a=1))
for f in FAMILIAS.values(): BUSCA.append(dict(t=f'Família {f["c"]}: {f["nome"]}', s=f['perg'], u=f'familias/{f["c"].lower()}.html', k=''))
for i in FALACIAS: BUSCA.append(dict(t=i['n'], s='Falácia: ' + i['d'], u=f'falacias/{slug(i["pt"])}.html', k=''))
for i in VIESES: BUSCA.append(dict(t=i['n'], s='Viés: ' + i['d'], u=f'vieses/{slug(i["pt"])}.html', k=''))

def llms_txt():
    """llms.txt e llms-full.txt: índice do site para assistentes de IA (llmstxt.org).
    O primeiro traz as seções com uma linha cada; o segundo, todos os argumentos, com a frase, a falha e o endereço."""
    u = lambda x: f'{SITE}/{en.caminho(x) if EN else x}'
    secoes = [
        (L('Como usar', 'How to use'), [
            (L('Comece aqui', 'Start here'), 'comece-aqui.html', L('o critério da senciência, os compromissos do guia e a diferença entre argumentos diretos e indiretos', 'the sentience criterion, the guide\'s commitments and the difference between direct and indirect arguments')),
            (L('Sobre o guia', 'About the guide'), 'sobre.html', L('o que é o projeto, o método, as fontes e o tom, quem é o autor e outros projetos: Ética, Política e Ciência Para Iniciantes, Senciência e Ética e Guia de Alimentos Éticos', 'what the project is, its method, sources and tone, who the author is and other projects: Ethics, Politics and Science for Beginners, Sentience and Ethics and the Ethical Food Guide')),
        ]),
        (L('Argumentos', 'Arguments'), [
            (L('Todos os argumentos', 'All arguments'), L('#argumentos', '#arguments'), L(f'mais de {MAIS_N} argumentos usados contra o veganismo e o antiespecismo, com a falha principal de cada um', f'more than {MAIS_N} arguments used against veganism and antispeciesism, each with its main flaw')),
            (L('As famílias', 'The families'), 'familias.html', L('os argumentos agrupados pela pergunta de fundo e pelo erro dominante', 'the arguments grouped by their underlying question and dominant error')),
            (L('Tipos de exploração', 'Types of exploitation'), 'exploracao.html', L('os argumentos reunidos por prática: alimentação, vestuário, pesquisa, entretenimento, esporte, pesca e caça, trabalho e companhia', 'the arguments grouped by practice: food, clothing, research, entertainment, sport, fishing and hunting, work and companionship')),
            (L('O raciocínio antivegano', 'The anti-vegan line of reasoning'), 'raciocinio.html', L('para onde a conversa vai depois que cada objeção é respondida', 'where the conversation goes after each objection is answered')),
            (L('Mapa de conexões', 'Map of connections'), 'mapa.html', L('as cadeias de objeções e as três raízes onde quase toda conversa termina', 'the chains of objections and the three roots where almost every conversation ends')),
            (L('Objeções políticas e éticas', 'Political and ethical objections'), 'objecoes-politicas.html', L('o que cada teoria ética ou política diz para excluir os animais, e por que isso contradiz o próprio princípio', 'what each ethical or political theory says to exclude animals, and why that contradicts its own principle')),
        ]),
        (L('Erros e vocabulário', 'Errors and vocabulary'), [
            (L('Falácias', 'Fallacies'), 'falacias.html', L('os erros de lógica que explicam boa parte do catálogo, cada um com página própria: o que é, uma analogia e onde aparece', 'the logical errors that explain much of the catalogue, each with its own page: what it is, an analogy and where it appears')),
            (L('Vieses', 'Biases'), 'vieses.html', L('os mecanismos psicológicos que tornam esses argumentos convincentes, cada um com página própria', 'the psychological mechanisms that make these arguments convincing, each with its own page')),
            (L('Glossário', 'Glossary'), 'glossario.html', L('os termos da ética animal, do veganismo e do debate sobre a exploração dos animais', 'the terms of animal ethics, veganism and the debate on animal exploitation')),
        ]),
        (L('Para o próprio movimento', 'For the movement itself'), [
            (L('Pare de dizer isso', 'Stop saying this'), 'argumentos-ruins.html', L(f'{len(RUINS)} argumentos usados por veganos que não resistem a exame, e como dizer melhor', f'{len(RUINS)} arguments used by vegans that do not survive scrutiny, and how to say them better')),
            (L('Além do veganismo', 'Beyond veganism'), 'alem-do-veganismo.html', L('antiespecismo e sencientismo, animais selvagens, mentes digitais e as correntes do movimento', 'antispeciesism and sentientism, wild animals, digital minds and the currents of the movement')),
        ]),
        (L('Praticar', 'Practice'), [
            (L('Debate simulado', 'Simulated debate'), 'debate.html', L('escolha a melhor resposta e veja para onde a conversa vai', 'pick the best answer and see where the conversation goes')),
            (L('Treinar respostas', 'Practice answers'), 'treino.html', L('cartões com a objeção de um lado e a falha principal do outro', 'cards with the objection on one side and the main flaw on the other')),
            (L('Biblioteca', 'Library'), 'biblioteca.html', L('livros e sites para aprender a argumentar pelos animais', 'books and websites for learning to argue for animals')),
        ]),
    ]
    txt = f'# {NOME}\n\n> {L("Toda objeção merece ser levada a sério. ", "Every objection deserves to be taken seriously. ")}{DESCRICAO}\n\n'
    txt += L('Site de acesso livre, sem cadastro. Cada argumento tem uma página com a versão mais forte da objeção, o que ela acerta, onde falha, uma réplica e as fontes.\n\n',
             'A free, open site, with no sign-up. Each argument has a page with the strongest version of the objection, what it gets right, where it fails, a reply and the sources.\n\n')
    licenca = L(f'Licença: textos originais sob CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); cite "{NOME}" com link.\n\n',
                f'License: original texts under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); cite "{NOME}" with a link.\n\n')
    txt += licenca
    for titulo, itens in secoes:
        txt += f'## {titulo}\n\n'
        for nome, caminho, d in itens:
            txt += f'- [{nome}]({u(caminho)}): {d}\n'
        txt += '\n'
    txt += L('## Lista completa\n\n- [Todos os argumentos, com a falha de cada um](', '## Full list\n\n- [Every argument, with its main flaw](') + u('llms-full.txt') + ')\n\n'
    txt += L(f'Versão em inglês: {SITE_EN}/\n', f'Portuguese version: {SITE_PT}/\n')
    escreve('llms.txt', txt)

    full = f'# {NOME}\n\n> ' + L(f'Os mais de {MAIS_N} argumentos do catálogo, com a frase, a falha principal e o endereço da resposta. Famílias em ordem; códigos DIR contestam o núcleo moral e códigos IND discutem saúde, ambiente, economia ou quem defende o veganismo.',
                                 f'The more than {MAIS_N} arguments in the catalogue, with the phrase, the main flaw and the address of the answer. Families in order; DIR codes challenge the moral core and IND codes discuss health, the environment, the economy or who defends veganism.') + '\n\n' + licenca
    for f in FAMILIAS.values():
        full += f'## {f["c"]}. {f["nome"]} ({L("Parte mista", "Mixed part") if f["mista"] else L("Parte", "Part") + " " + f["parte"]})\n\n{f["perg"]}\n\n'
        for a in f['args']:
            full += f'- [{a["c"]}. {a["frase"]}]({u("argumentos/" + a["slug"] + ".html")}) ({a["parte"]}): {a["falha"]}\n'
        full += '\n'
    # Uma página por falácia e por viés: o que é, uma analogia, os argumentos em que aparece e os deslizes de quem defende os animais
    for lista, pasta, tit in ((FALACIAS, 'falacias', L('## Falácias', '## Fallacies')), (VIESES, 'vieses', L('## Vieses', '## Biases'))):
        full += tit + '\n\n' + ''.join(f'- [{x["n"]}]({u(pasta + "/" + slug(x["pt"]) + ".html")}): {x["d"]}\n' for x in lista) + '\n'
    full += L('## Pare de dizer isso\n\n', '## Stop saying this\n\n')
    for r in RUINS:
        full += f'- [{r["c"]}. {r["frase"]}]({u("ruins/" + SLUG_RUIM[r["c"].lower()] + ".html")}): {r["por"][0]}\n'
    full += L('\n## Objeções políticas e éticas\n\n', '\n## Political and ethical objections\n\n')
    for t in politicas.TEORIAS:
        full += f'- [{t["t"]}]({u("politicas/" + t["s"] + ".html")}): {t["frase"]} {t["principio"]}\n'
    full += L('\n## Além do veganismo\n\n', '\n## Beyond veganism\n\n')
    for x in alem.PAGINAS:
        full += f'- [{x["t"]}]({u("alem/" + x["s"] + ".html")}): {x["res"]}\n'
    escreve('llms-full.txt', full)

def escreve(rel, txt):
    alvo = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(alvo), exist_ok=True)
    open(alvo, 'w', encoding='utf-8', newline='\n').write(txt)
if EN: en.copia_assets(os.path.join(ROOT, 'assets'), os.path.join(OUT, 'assets'))
_busca = nova_url(json.dumps(BUSCA, ensure_ascii=False, separators=(',', ':')))
_busca = json.loads(en.traduz_html(_busca) if EN else _busca)
# Cada item ganha a descrição (d) e as palavras do conteúdo (c) da página; páginas sem item próprio entram com título e descrição.
# A ordem dos resultados é decidida em assets/app.js: título, subtítulo, descrição e, por fim, conteúdo.
_cobertas = set()
for _b in _busca:
    _p, _ancora = (_b['u'].split('#') + [''])[:2]
    _info = INDICE.get(_p)
    if not _info: continue
    _b['d'] = '' if _ancora else _info['d']
    _b['c'] = '' if _ancora else _info['c']
    if not _ancora: _cobertas.add(_p)
for _p, _info in INDICE.items():
    if _p not in _cobertas: _busca.append(dict(t=_info['t'], s=_info['d'], u=_p, k='', d='', c=_info['c']))
escreve('assets/busca.json', json.dumps(_busca, ensure_ascii=False, separators=(',', ':')))
# ---------- redirecionamentos ----------
# Todos os endereços antigos entram num mapa (caminho antigo -> caminho novo, em português) e são resolvidos até a página final,
# para nunca gravar um stub que aponta para outro stub. No fim, check_stubs() falha se algum stub do disco aponta para página
# inexistente ou para outro stub.
# Códigos antigos que já não existem (antes das renumerações de 13 a 18/11) -> slug publicado do argumento que eles viraram.
CODIGOS_ANTIGOS = {
    'b20': 'a-vitela-aproveita-os-bezerros-que-nascem-na-producao-de-leite', 'b21': 'foie-gras-e-uma-iguaria-tradicional-e-patos-comem-muito-por-natureza',
    'b22': 'lagosta-cozida-viva-nao-sente-nada-e-fica-mais-fresca', 'f13': 'voce-comeria-animais-se-alguem-te-pagasse-bem',
    'h30': 'couro-e-la-sao-mais-sustentaveis-que-os-sinteticos-que-sao-plastico', 'h31': 'carne-de-canguru-e-a-carne-mais-sustentavel-que-existe',
    'h32': 'o-gado-evita-incendios-e-o-boi-bombeiro', 'i38': 'o-passarinho-nasceu-na-gaiola-solto-ele-nao-sobrevive',
    'i39': 'os-animais-do-circo-sao-bem-tratados-e-fazem-parte-da-familia', 'i40': 'a-coleira-de-choque-e-so-um-estimulo-nao-machuca-o-cachorro',
    'm11': 'quem-ainda-nao-nasceu-nao-importa', 'm12': 'isso-e-ficcao-cientifica-temos-problemas-reais-agora',
    'm13': 'sencientistas-sao-contra-a-preservacao-das-especies-e-da', 'm14': 'sencientistas-querem-acabar-com-as-florestas',
    'm15': 'sencientistas-dao-o-mesmo-peso-a-insetos-invertebrados-e-mamiferos', 'm16': 'sencientistas-defendem-o-parasitismo',
}
# Slugs trocados antes do registro de slugs (data/novos/slugs.json) -> slug publicado de hoje (congelado no registro,
# então não depende do código, que o script de renumeração pode mudar). Daqui em diante, título novo não muda a URL.
SLUGS_ANTIGOS_PT = {
    'matar-insetos-nos-protege': 'voce-tambem-mata-mosquitos-e-ratos-em-casa',  # antigo F7 unido ao F6 (2026-11-19)
    'a-caca-de-trofeu-financia-a-conservacao': 'a-caca-esportiva-financia-a-conservacao',  # títulos trocados em 2026-11-20
    'sencientistas-defendem-o-parasitismo': 'sencientistas-defendem-parasitas',
    'os-domesticos-sao-responsabilidade-nossa-os-selvagens-nao': 'os-animais-domesticos-sao-responsabilidade-nossa-os-selvagens-nao',
}
SLUGS_ANTIGOS_EN = {'so-should-we-stop-lions-from-hunting': 'should-we-stop-lions-from-hunting-them-then', 'so-on-a-desert-island-would-you-kill-a-person-to-eat': 'on-a-desert-island-would-you-kill-a-person-to-eat-then',
                    'killing-insects-protects-us': 'you-also-kill-mosquitoes-and-rats-at-home', 'trophy-hunting-funds-conservation': 'sport-hunting-funds-conservation',
                    'sentientists-defend-parasitism': 'sentientists-defend-parasites'}
def mapa_redirecionamentos():
    lg = 'en' if EN else 'pt'
    R = {}
    if not EN:  # o site em inglês já nasce com os endereços legíveis
        for velho, novo in SLUG_ARG.items(): R[f'argumentos/{velho}.html'] = f'argumentos/{novo}.html'
        for velho, novo in SLUG_RUIM.items(): R[f'ruins/{velho}.html'] = f'ruins/{novo}.html'
        for velho, s_ in CODIGOS_ANTIGOS.items():
            if velho not in SLUG_ARG: R[f'argumentos/{velho}.html'] = f'argumentos/{s_}.html'
    R['alem/definicao-de-veganismo.html'] = 'alem/o-que-e-veganismo.html'  # página renomeada em 2026-11-24
    for velho, s_ in (SLUGS_ANTIGOS_EN if EN else SLUGS_ANTIGOS_PT).items():
        R[f'argumentos/{velho}.html'] = f'argumentos/{s_}.html'
    for velho, cod in _REG['retirados'][lg].items():  # argumentos removidos ou unidos: vão para o argumento que os absorveu ou para a família
        if velho.startswith('ruins/'): R[velho + '.html'] = 'argumentos-ruins.html'
        elif cod in UNIDOS: R[velho + '.html'] = f'argumentos/{SLUG_ARG[UNIDOS[cod][0].lower()]}.html'
        elif cod[:1] in FAMILIAS: R[velho + '.html'] = f'familias/{cod[0].lower()}.html'
        else: R[velho + '.html'] = 'index.html'
    for velho, cod in _REG['retirados'][lg].items():  # absorvidos na revisão de 2026-11-20 vão para o argumento que ficou
        if cod in ABSORVIDOS: R[velho + '.html'] = f'argumentos/{SLUG_ARG[ABSORVIDOS[cod].lower()]}.html' if ABSORVIDOS[cod] else 'argumentos-ruins.html'
    for cod, novo in ABSORVIDOS.items():  # os endereços por código dos absorvidos, enquanto o código não for reaproveitado
        if cod.lower() not in SLUG_ARG: R[f'argumentos/{cod.lower()}.html'] = f'argumentos/{SLUG_ARG[novo.lower()]}.html' if novo else 'argumentos-ruins.html'
    if not EN:  # endereços por código que foram páginas de verdade (e estão no Google): vão para o conteúdo que tinham,
        for velho, novo in _REG.get('codigos_pt', {}).items():  # e não para quem tem o código depois das renumerações
            R[velho + '.html'] = novo + '.html'
    return R
def redireciona(velho, novo):
    """Grava o stub de velho (caminho em português) apontando para novo, já resolvido até a página final."""
    if EN: velho, novo = en.caminho(velho), en.caminho(novo)
    rel = __import__('posixpath').relpath(novo, __import__('posixpath').dirname(velho))
    alvo = f'{SITE}/{"" if novo == "index.html" else novo}'
    t = ('en', 'Page moved', 'This page has moved.') if EN else ('pt-BR', 'Página movida', 'Esta página mudou de endereço.')
    escreve(velho, f'<!doctype html><html lang="{t[0]}"><head><meta charset="utf-8"/><title>{t[1]}</title><meta name="robots" content="noindex"/><link rel="canonical" href="{alvo}"/><meta http-equiv="refresh" content="0; url={rel}"/><script>location.replace("{rel}" + location.hash)</script></head><body><p><a href="{rel}">{t[2]}</a></p></body></html>\n')
_FEITAS = set(PAGINAS)
_R = mapa_redirecionamentos()
for velho, novo in _R.items():
    vistos = {velho}
    while novo in _R and novo not in vistos:  # segue as trocas conhecidas até a página final
        vistos.add(novo); novo = _R[novo]
    final = en.caminho(novo) if EN else novo
    if final not in _FEITAS: raise SystemExit(f'Redirecionamento sem destino: {velho} -> {novo}')
    if (en.caminho(velho) if EN else velho) in _FEITAS: raise SystemExit(f'Redirecionamento sobrescreveria uma página: {velho}')
    redireciona(velho, novo)
def check_stubs():
    """Todo stub no disco (gerado agora ou sobra de builds antigos) tem de apontar para uma página real, nunca para outro stub."""
    ruins_ = []
    for pasta, _, arqs in os.walk(OUT):
        if '.git' in pasta or '_livro' in pasta: continue
        for a in arqs:
            if not a.endswith('.html'): continue
            p = os.path.join(pasta, a); t = open(p, encoding='utf-8').read()
            m = re.search(r'http-equiv="refresh" content="0; url=([^"]+)"', t)
            if not m: continue
            alvo = os.path.normpath(os.path.join(pasta, m[1]))
            rel = os.path.relpath(p, OUT).replace(os.sep, '/')
            if not os.path.exists(alvo): ruins_.append(f'{rel} -> {m[1]} (não existe)')
            elif 'http-equiv="refresh"' in open(alvo, encoding='utf-8').read(): ruins_.append(f'{rel} -> {m[1]} (é outro stub)')
    if ruins_: raise SystemExit('Stubs com problema:\n  ' + '\n  '.join(ruins_))
check_stubs()
import icones; icones.gera(L(f'mais de {MAIS_N}', f'more than {MAIS_N}'), os.path.join(OUT, 'assets'), 'en' if EN else 'pt')
escreve('assets/icon.svg', LOGO.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ').replace(' aria-hidden="true"', '') + '\n')
escreve('manifest.webmanifest', json.dumps(dict(name=NOME, short_name=CURTO, start_url='/', display='standalone', background_color='#fcfaf5', theme_color='#0a3703', lang='en' if EN else 'pt-BR', icons=[dict(src='assets/icon.svg', sizes='any', type='image/svg+xml'), dict(src='assets/icon-192.png', sizes='192x192', type='image/png'), dict(src='assets/icon-512.png', sizes='512x512', type='image/png', purpose='any maskable')]), ensure_ascii=False, indent=1))
escreve('robots.txt', f'User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n')
def _alt(p):
    """Versões do mesmo conteúdo nos dois idiomas, também no sitemap (além do hreflang no head de cada página)."""
    if not BILINGUE or p in PT_ONLY: return ''
    u_pt, u_en = ALTERNA[p]
    return f'<xhtml:link rel="alternate" hreflang="pt-BR" href="{u_pt}"/><xhtml:link rel="alternate" hreflang="en" href="{u_en}"/><xhtml:link rel="alternate" hreflang="x-default" href="{u_pt}"/>'
urls = ''.join(f'\n<url><loc>{SITE}/{"" if p == "index.html" else p}</loc><lastmod>{LASTMOD.get(p, ATUALIZADO)}</lastmod>{_alt(p)}</url>' for p in PAGINAS if p != '404.html')
_LM['en' if EN else 'pt'] = dict(sorted(_LM_NOVO.items()))
open(LASTMOD_JSON, 'w', encoding='utf-8', newline='\n').write(json.dumps(_LM, ensure_ascii=False, indent=1) + '\n')
escreve('sitemap.xml', f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">{urls}\n</urlset>\n')
if EN:
    escreve('CNAME', 'fortheanimals.biblioverse.org\n'); escreve('.nojekyll', '')
llms_txt()
print(len(PAGINAS), 'páginas geradas' if not EN else 'pages built in English')
if EN: en.relatorio(OUT)
