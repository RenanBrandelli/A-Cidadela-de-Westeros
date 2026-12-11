# A Cidadela de Westeros

API REST em **FastAPI + SQLModel (SQLite)** para catalogar os personagens e as casas de Westeros.

## Como rodar

```bash
python -m venv venv
venv\Scripts\activate        # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
uvicorn main:app --reload
```

Documentação interativa (Swagger): http://127.0.0.1:8000/docs  
O banco `cidadela.db` é criado automaticamente na primeira execução.

## Testes

```bash
pytest
```

Os testes usam um SQLite em memória, então não mexem no `cidadela.db`.

## Endpoints

### Personagens

| Método | Rota | O que faz |
|---|---|---|
| POST | `/personagens` | Cria (201). Liga à casa de mesmo nome, se ela existir |
| GET | `/personagens` | Lista. Filtros: `casa`, `nome`, `vivo`. Paginação: `offset`, `limit` (1–100, padrão 20) |
| GET | `/personagens/estatisticas` | Total, vivos, mortos e contagem por casa |
| GET | `/personagens/{id}` | Detalhe (404 se não existe) |
| PUT | `/personagens/{id}` | Substitui todos os campos |
| PATCH | `/personagens/{id}` | Atualiza só os campos enviados |
| DELETE | `/personagens/{id}` | Remove (204) |

### Casas

| Método | Rota | O que faz |
|---|---|---|
| POST | `/casas` | Cria (201). Nome repetido devolve 409 e personagens já cadastrados dessa casa são vinculados |
| GET | `/casas` | Lista |
| GET | `/casas/{id}` | Detalhe |
| PUT | `/casas/{id}` | Atualiza. Renomear atualiza o nome nos personagens da casa; nome repetido devolve 409 |
| DELETE | `/casas/{id}` | Remove (204). Os personagens continuam existindo, só perdem o vínculo |
| GET | `/casas/{id}/personagens` | Personagens da casa |

### Regras de validação (422)

- `nome` e `casa` do personagem não podem ser vazios; `nome` da casa também não.
- `idade` não pode ser negativa.
- Os filtros `casa` e `nome` ignoram maiúsculas/minúsculas.

## Exemplo

```bash
curl -X POST http://127.0.0.1:8000/personagens \
  -H "Content-Type: application/json" \
  -d '{"nome": "Arya Stark", "casa": "Stark", "titulo": "Ninguém", "idade": 18, "vivo": true}'
```
