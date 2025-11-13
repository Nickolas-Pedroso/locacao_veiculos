import json
import os

from flask import Flask, render_template, request, redirect, url_for

try:
    import google.generativeai as genai
except ImportError:  # biblioteca ainda nao instalada
    genai = None

app = Flask(__name__)

# Simulacao simples de um banco de dados.
veiculos = {
    'compactos': [
        {
            'id': 1,
            'nome': 'Fiat Mobi',
            'opcionais': ['Ar condicionado', 'Vidros eletricos'],
            'valor': 80.00,
            'foto': 'mobi.jpg',
            'unidades_vendidas': 42,
            'avaliacao_media': 4.6,
            'total_feedbacks': 128,
        },
        {
            'id': 2,
            'nome': 'Renault Kwid',
            'opcionais': ['Ar condicionado'],
            'valor': 75.00,
            'foto': 'kwid.jpg',
            'unidades_vendidas': 35,
            'avaliacao_media': 4.3,
            'total_feedbacks': 102,
        },
    ],
    'suvs': [
        {
            'id': 3,
            'nome': 'Jeep Renegade',
            'opcionais': ['Ar condicionado', 'Multimidia', 'Direcao eletrica'],
            'valor': 150.00,
            'foto': 'renegade.jpg',
            'unidades_vendidas': 28,
            'avaliacao_media': 4.8,
            'total_feedbacks': 210,
        },
        {
            'id': 4,
            'nome': 'Nissan Kicks',
            'opcionais': ['Ar condicionado', 'Direcao eletrica'],
            'valor': 140.00,
            'foto': 'kicks.jpg',
            'unidades_vendidas': 31,
            'avaliacao_media': 4.4,
            'total_feedbacks': 173,
        },
    ],
    'esportivos': [
        {
            'id': 5,
            'nome': 'Ford Mustang',
            'opcionais': ['Motor V8', 'Cambio automatico', 'Bancos de couro'],
            'valor': 350.00,
            'foto': 'mustang.jpg',
            'unidades_vendidas': 8,
            'avaliacao_media': 4.9,
            'total_feedbacks': 320,
        }
    ],
}


def gerar_recomendacao_inteligente(qtd=3):
    """Retorna as principais sugestoes com base nos carros mais alugados."""
    todos = []
    total_vendas = 0
    for categoria_nome, lista in veiculos.items():
        for veiculo in lista:
            vendas = veiculo.get('unidades_vendidas', 0)
            total_vendas += vendas
            todos.append((categoria_nome, veiculo))

    if total_vendas == 0:
        return []

    todos.sort(key=lambda item: item[1].get('unidades_vendidas', 0), reverse=True)
    sugestoes = []
    for categoria_nome, veiculo in todos[:qtd]:
        vendas = veiculo.get('unidades_vendidas', 0)
        score = vendas / total_vendas
        avaliacao = veiculo.get('avaliacao_media', 0)
        feedbacks = veiculo.get('total_feedbacks', 0)
        estrelas_preenchidas = int(avaliacao)
        tem_meia_estrela = (avaliacao - estrelas_preenchidas) >= 0.5
        estrelas_vazias = 5 - estrelas_preenchidas - (1 if tem_meia_estrela else 0)
        sugestoes.append({
            'categoria': categoria_nome,
            'veiculo': veiculo,
            'score': round(score, 3),
            'justificativa': f"{vendas} locacoes confirmadas nos ultimos 30 dias.",
            'avaliacao': round(avaliacao, 1),
            'feedbacks': feedbacks,
            'estrelas_preenchidas': estrelas_preenchidas,
            'tem_meia_estrela': tem_meia_estrela,
            'estrelas_vazias': estrelas_vazias,
        })
    return sugestoes


def _limpar_resposta_json(texto):
    """Remove delimitadores de bloco de codigo antes de fazer json.loads."""
    if not texto:
        return ""
    texto = texto.strip()
    if texto.startswith("```"):
        partes = texto.split("```")
        if len(partes) >= 2:
            texto = partes[1]
    return texto.strip()


def gerar_recomendacao_com_gemini(qtd=3):
    """Consulta o Gemini para trazer as recomendacoes mais recentes."""
    if genai is None:
        app.logger.info("google-generativeai nao instalado; usando fallback local.")
        return []

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        app.logger.info("Variavel GEMINI_API_KEY nao configurada.")
        return []

    veiculos_json = json.dumps(veiculos)
    prompt = f"""
    Voce auxilia uma locadora de carros e recebeu o seguinte inventario (JSON):
    {veiculos_json}

    Retorne apenas JSON no formato:
    {{
      "sugestoes": [
        {{
          "categoria": "nome_da_categoria",
          "veiculo": <objeto original do veiculo escolhido>,
          "score": <numero entre 0 e 1>,
          "justificativa": "texto curto",
          "avaliacao": <float>,
          "feedbacks": <int>,
          "estrelas_preenchidas": <int>,
          "tem_meia_estrela": <true|false>,
          "estrelas_vazias": <int>
        }}
      ]
    }}

    Escolha ate {qtd} veiculos priorizando os mais alugados.
    Nao adicione comentarios fora do JSON.
    """

    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")
        response = model.generate_content(prompt)
        resposta_texto = getattr(response, "text", "") or ""
        resposta_limpa = _limpar_resposta_json(resposta_texto)
        dados = json.loads(resposta_limpa)
        sugestoes = dados.get("sugestoes", [])
    except Exception as exc:  # qualquer erro volta para o fallback
        app.logger.warning("Falha ao consultar Gemini: %s", exc)
        return []

    return sugestoes[:qtd]


@app.route('/')
def index():
    categorias = ['suvs'] + [categoria for categoria in veiculos.keys() if categoria != 'suvs']
    suvs_destaque = veiculos.get('suvs', [])
    ia_sugestoes = gerar_recomendacao_com_gemini()
    if not ia_sugestoes:
        ia_sugestoes = gerar_recomendacao_inteligente()
    return render_template('index.html', categorias=categorias, suvs_destaque=suvs_destaque, ia_sugestoes=ia_sugestoes)


@app.route('/categoria/<categoria_nome>')
def ver_categoria(categoria_nome):
    if categoria_nome in veiculos:
        lista_veiculos = veiculos[categoria_nome]
        return render_template('categoria.html', categoria=categoria_nome, veiculos=lista_veiculos)
    else:
        return "Categoria nao encontrada", 404


@app.route('/checkout/<int:veiculo_id>')
def checkout(veiculo_id):
    veiculo_selecionado = None
    for categoria in veiculos.values():
        for veiculo in categoria:
            if veiculo['id'] == veiculo_id:
                veiculo_selecionado = veiculo
                break
        if veiculo_selecionado:
            break

    if veiculo_selecionado:
        return render_template('checkout.html', veiculo=veiculo_selecionado)
    else:
        return "Veiculo nao encontrado", 404


if __name__ == '__main__':
    app.run(debug=True)
