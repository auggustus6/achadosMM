#!/usr/bin/env python3
"""AchadosMM: escolhe a oferta da BASE DO SITE para o envio ao grupo (tarefa "AchadosMM — envio ao grupo").

Uso:
  python3 scripts/envio.py ofertas.js enviados.json --hoje AAAA-MM-DD
    enviados.json = lista das linhas da Fila dos últimos 30 dias com status enviado/enviado-texto/enviando:
                    [{"data": "AAAA-MM-DD", "titulo": D, "tipo": S, "id": V, "categoria": C}, ...]
  Imprime o item escolhido (JSON do ofertas.js) ou "NENHUM".
  Só escolhe item com preço conferido há no máximo 2 dias (--max-dias-preco); sem isso, "NENHUM".

Regras (decisão do Erick em 23/11: nada de repetir produto):
  - candidatos: ativo, link meli.la, imagem, ciclo Quinzenal/Mensal/Bimestral/Trimestral,
    ou ACHADO sem ciclo com 25% ou mais de desconto e +100 vendidos (Erick em 01/12: "pega coisa mais legal");
  - fora: o mesmo produto (id ou título) enviado nos últimos 30 dias; mesmo tipo ou mesma família (1ª palavra do título: luva, bobina, etiqueta,
    saco...) enviados nos últimos 7 dias, e categoria já enviada hoje;
  - ordem: preço conferido hoje > preço de até 7 dias > sem preço; depois faixa de desconto
    (30%+, 15%+, algum, nenhum); item de R$ 20 ou mais antes dos baratinhos; maior desconto; mais vendidos;
    quantidade no título; ciclo mais curto.
"""
import argparse, datetime as dt, json, re, sys, unicodedata

CICLOS = ['Quinzenal', 'Mensal', 'Bimestral', 'Trimestral']
PARAR = {'de', 'da', 'do', 'para', 'com', 'e', 'em', 'kit', 'refil', 'caixa', 'pacote', 'rolo', 'par'}
sys.path.insert(0, __import__('os').path.dirname(__file__))
from postagem import separa_qtd  # noqa: E402


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9 ]+', ' ', s)


def familia(titulo):
    for w in norm(titulo).split():
        if w not in PARAR and not w.isdigit() and len(w) > 2:
            return w
    return ''


def _desc(o):
    p, de = o.get('preco'), o.get('precoDe')
    return 1 - p / de if p and de and de > p else 0


def ler_ofertas(caminho):
    t = open(caminho, encoding='utf-8').read()
    return json.loads(t[t.index('\nwindow.ACHADOS = ') + 18:t.rindex(';')])['ofertas']


def escolher(ofertas, enviados, hoje, dias_familia=7, max_dias_preco=None):
    h = dt.date.fromisoformat(hoje)

    def recente(d, n):
        try:
            return 0 <= (h - dt.date.fromisoformat(str(d).lstrip("'")[:10])).days < n
        except ValueError:
            return False
    ids = {e.get('id') for e in enviados if recente(e.get('data'), 30) and e.get('id')}
    titulos = {norm(e.get('titulo')) for e in enviados if recente(e.get('data'), 30)}
    tipos = {e.get('tipo') for e in enviados if recente(e.get('data'), dias_familia) and e.get('tipo')}
    fams = {familia(e.get('titulo')) for e in enviados if recente(e.get('data'), dias_familia)}
    cats_hoje = {e.get('categoria') for e in enviados if recente(e.get('data'), 1)}
    cand = []
    for o in ofertas:
        if o.get('ativo') is False or not str(o.get('link', '')).startswith('https://meli.la/') or not o.get('imagem'):
            continue
        if o.get('id') in ids or norm(o.get('titulo')) in titulos or o.get('tipo') in tipos:
            continue
        # Erick em 01/12: "pega coisa mais legal". Além da recompra, entra o ACHADO: item sem ciclo
        # (equipamento, utensílio) com desconto de 25% ou mais e +100 vendidos.
        if o.get('ciclo') not in CICLOS and not (_desc(o) >= 0.25 and (o.get('vendidosNum') or 0) >= 100):
            continue
        if familia(o.get('titulo')) in fams or o.get('categoria') in cats_hoje:
            continue
        if max_dias_preco is not None:
            try:
                dp = (h - dt.date.fromisoformat(o.get('vistoEm') or '')).days
            except ValueError:
                continue
            if not o.get('preco') or not 0 <= dp <= max_dias_preco:
                continue
        cand.append(o)

    def chave(o):
        try:
            dias = (h - dt.date.fromisoformat(o.get('vistoEm') or '')).days if o.get('preco') else 99
        except ValueError:
            dias = 99
        grupo = 0 if dias == 0 else (1 if 0 < dias <= 7 else 2)
        tem_qtd = 0 if separa_qtd(o.get('titulo') or '')[1] else 1
        desc = _desc(o)
        # Erick em 01/12: chega de post sem graça (copo, filtro de papel, sem desconto).
        # Primeiro o desconto (faixas), depois item de valor (R$ 20 ou mais), depois mais vendidos.
        faixa = 0 if desc >= 0.30 else (1 if desc >= 0.15 else (2 if desc > 0 else 3))
        barato_demais = 1 if (o.get('preco') or 0) < 20 else 0
        ciclo = CICLOS.index(o['ciclo']) if o.get('ciclo') in CICLOS else len(CICLOS)
        return (grupo, faixa, barato_demais, -desc, -(o.get('vendidosNum') or 0), tem_qtd, ciclo, dias)
    cand.sort(key=chave)
    if not cand and dias_familia > 4:
        return escolher(ofertas, enviados, hoje, 4, max_dias_preco)
    return cand[0] if cand else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ofertas')
    ap.add_argument('enviados')
    ap.add_argument('--hoje', required=True)
    ap.add_argument('--max-dias-preco', type=int, default=2,
                    help='só escolhe item com preço conferido há no máximo N dias (decisão do Erick em 23/11: sem preço, não envia)')
    a = ap.parse_args()
    o = escolher(ler_ofertas(a.ofertas), json.load(open(a.enviados, encoding='utf-8')), a.hoje, max_dias_preco=a.max_dias_preco)
    print(json.dumps(o, ensure_ascii=False) if o else 'NENHUM')


if __name__ == '__main__':
    main()
