import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from main import app, get_session

ARYA = {"nome": "Arya Stark", "casa": "Stark", "titulo": "Ninguém", "idade": 18, "vivo": True}


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)

    def session_teste():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = session_teste
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_crud_completo(client):
    r = client.post("/personagens", json=ARYA)
    assert r.status_code == 201
    id = r.json()["id"]

    assert client.get(f"/personagens/{id}").json()["nome"] == "Arya Stark"

    r = client.put(f"/personagens/{id}", json={**ARYA, "idade": 19})
    assert r.status_code == 200 and r.json()["idade"] == 19

    assert client.delete(f"/personagens/{id}").status_code == 204
    assert client.get(f"/personagens/{id}").status_code == 404


def test_404(client):
    assert client.get("/personagens/999").status_code == 404
    assert client.put("/personagens/999", json=ARYA).status_code == 404
    assert client.delete("/personagens/999").status_code == 404


@pytest.mark.parametrize("dados", [
    {"casa": "Stark"},
    {"nome": "Jon"},
    {**ARYA, "idade": -1},
])
def test_validacao_422(client, dados):
    assert client.post("/personagens", json=dados).status_code == 422


def test_filtro_e_paginacao(client):
    client.post("/personagens", json=ARYA)
    client.post("/personagens", json={"nome": "Sansa Stark", "casa": "Stark"})
    client.post("/personagens", json={"nome": "Cersei", "casa": "Lannister"})

    assert len(client.get("/personagens?casa=Stark").json()) == 2
    assert len(client.get("/personagens?offset=1&limit=1").json()) == 1


def test_extras(client):
    id = client.post("/personagens", json=ARYA).json()["id"]
    client.post("/personagens", json={"nome": "Ned Stark", "casa": "Stark", "vivo": False})

    r = client.patch(f"/personagens/{id}", json={"titulo": "Uma garota"})
    assert r.json()["titulo"] == "Uma garota" and r.json()["idade"] == 18
    assert client.patch(f"/personagens/{id}", json={"idade": -5}).status_code == 422

    assert len(client.get("/personagens?nome=Arya").json()) == 1
    assert len(client.get("/personagens?vivo=false").json()) == 1

    est = client.get("/personagens/estatisticas").json()
    assert est == {"total": 2, "vivos": 1, "mortos": 1, "por_casa": {"Stark": 2}}


def test_casa_ligada_ao_personagem(client):
    casa = client.post("/casas", json={"nome": "Stark", "lema": "O inverno está chegando", "regiao": "Norte"}).json()
    p = client.post("/personagens", json=ARYA).json()
    assert p["casa_id"] == casa["id"]
    assert len(client.get(f"/casas/{casa['id']}/personagens").json()) == 1
    assert client.post("/casas", json={"nome": "Stark"}).status_code == 409


def test_filtros_ignoram_maiusculas(client):
    client.post("/personagens", json=ARYA)
    assert len(client.get("/personagens?casa=stark").json()) == 1
    assert len(client.get("/personagens?nome=aRyA").json()) == 1


def test_casa_criada_depois_liga_personagens_existentes(client):
    p = client.post("/personagens", json=ARYA).json()
    assert p["casa_id"] is None
    casa = client.post("/casas", json={"nome": "Stark"}).json()
    assert client.get(f"/personagens/{p['id']}").json()["casa_id"] == casa["id"]


def test_casa_put_e_delete(client):
    casa = client.post("/casas", json={"nome": "Stark"}).json()
    client.post("/casas", json={"nome": "Lannister"})
    p = client.post("/personagens", json=ARYA).json()

    # renomear propaga o novo nome aos personagens
    r = client.put(f"/casas/{casa['id']}", json={"nome": "Winterfell", "lema": "O inverno está chegando"})
    assert r.status_code == 200 and r.json()["lema"] == "O inverno está chegando"
    assert client.get(f"/personagens/{p['id']}").json()["casa"] == "Winterfell"

    # nome já usado por outra casa
    assert client.put(f"/casas/{casa['id']}", json={"nome": "Lannister"}).status_code == 409

    # remover a casa mantém o personagem, sem vínculo
    assert client.delete(f"/casas/{casa['id']}").status_code == 204
    assert client.get(f"/casas/{casa['id']}").status_code == 404
    assert client.get(f"/personagens/{p['id']}").json()["casa_id"] is None


def test_casa_404(client):
    assert client.put("/casas/999", json={"nome": "X"}).status_code == 404
    assert client.delete("/casas/999").status_code == 404
    assert client.get("/casas/999/personagens").status_code == 404


def test_estatisticas_vazio(client):
    assert client.get("/personagens/estatisticas").json() == {"total": 0, "vivos": 0, "mortos": 0, "por_casa": {}}
