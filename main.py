from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from sqlalchemy import func
from sqlmodel import Field, Session, SQLModel, create_engine, select

engine = create_engine("sqlite:///cidadela.db", connect_args={"check_same_thread": False})


# ---------- Modelos ----------

class CasaIn(SQLModel):
    nome: str = Field(min_length=1, unique=True)
    lema: Optional[str] = None
    regiao: Optional[str] = None


class Casa(CasaIn, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class PersonagemIn(SQLModel):
    nome: str = Field(min_length=1)
    casa: str = Field(min_length=1)
    titulo: Optional[str] = None
    idade: Optional[int] = Field(default=None, ge=0)
    vivo: bool = True


class PersonagemPatch(SQLModel):
    nome: Optional[str] = Field(default=None, min_length=1)
    casa: Optional[str] = Field(default=None, min_length=1)
    titulo: Optional[str] = None
    idade: Optional[int] = Field(default=None, ge=0)
    vivo: Optional[bool] = None


class Personagem(PersonagemIn, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    casa_id: Optional[int] = Field(default=None, foreign_key="casa.id")


# ---------- App e helpers ----------

@asynccontextmanager
async def lifespan(app):
    SQLModel.metadata.create_all(engine)
    yield


app = FastAPI(title="A Cidadela de Westeros", lifespan=lifespan)


def get_session():
    with Session(engine) as session:
        yield session


def salvar(session, obj):
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


def buscar(session, modelo, id):
    obj = session.get(modelo, id)
    if not obj:
        raise HTTPException(404, f"{modelo.__name__} não encontrado")
    return obj


def casa_por_nome(session, nome):
    return session.exec(select(Casa).where(Casa.nome == nome)).first()


def ligar_casa(session, p):
    """Preenche p.casa_id com a casa de mesmo nome (ou None se ela ainda não existe)."""
    casa = casa_por_nome(session, p.casa)
    p.casa_id = casa.id if casa else None


def personagens_com(session, coluna, valor):
    return session.exec(select(Personagem).where(coluna == valor)).all()


# ---------- Personagens ----------

@app.post("/personagens", response_model=Personagem, status_code=201)
def criar_personagem(dados: PersonagemIn, session: Session = Depends(get_session)):
    p = Personagem.model_validate(dados)
    ligar_casa(session, p)
    return salvar(session, p)


@app.get("/personagens", response_model=list[Personagem])
def listar_personagens(
    casa: Optional[str] = None,
    nome: Optional[str] = None,
    vivo: Optional[bool] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    query = select(Personagem)
    if casa:
        query = query.where(func.lower(Personagem.casa) == casa.lower())
    if nome:
        query = query.where(Personagem.nome.icontains(nome))
    if vivo is not None:
        query = query.where(Personagem.vivo == vivo)
    return session.exec(query.order_by(Personagem.id).offset(offset).limit(limit)).all()


# Precisa vir antes de /personagens/{id}, senão "estatisticas" seria lido como id.
@app.get("/personagens/estatisticas")
def estatisticas(session: Session = Depends(get_session)):
    por_casa = dict(session.exec(select(Personagem.casa, func.count()).group_by(Personagem.casa)).all())
    vivos = session.exec(select(func.count()).select_from(Personagem).where(Personagem.vivo.is_(True))).one()
    total = sum(por_casa.values())
    return {"total": total, "vivos": vivos, "mortos": total - vivos, "por_casa": por_casa}


@app.get("/personagens/{id}", response_model=Personagem)
def ver_personagem(id: int, session: Session = Depends(get_session)):
    return buscar(session, Personagem, id)


@app.put("/personagens/{id}", response_model=Personagem)
def atualizar_personagem(id: int, dados: PersonagemIn, session: Session = Depends(get_session)):
    p = buscar(session, Personagem, id)
    p.sqlmodel_update(dados.model_dump())
    ligar_casa(session, p)
    return salvar(session, p)


@app.patch("/personagens/{id}", response_model=Personagem)
def atualizar_parcial(id: int, dados: PersonagemPatch, session: Session = Depends(get_session)):
    p = buscar(session, Personagem, id)
    p.sqlmodel_update(dados.model_dump(exclude_unset=True))
    ligar_casa(session, p)
    return salvar(session, p)


@app.delete("/personagens/{id}", status_code=204)
def remover_personagem(id: int, session: Session = Depends(get_session)):
    session.delete(buscar(session, Personagem, id))
    session.commit()
    return Response(status_code=204)


# ---------- Casas ----------

@app.post("/casas", response_model=Casa, status_code=201)
def criar_casa(dados: CasaIn, session: Session = Depends(get_session)):
    if casa_por_nome(session, dados.nome):
        raise HTTPException(409, "Casa já cadastrada")
    casa = salvar(session, Casa.model_validate(dados))
    # personagens criados antes da casa existir passam a apontar para ela
    for p in personagens_com(session, Personagem.casa, casa.nome):
        p.casa_id = casa.id
        session.add(p)
    return salvar(session, casa)  # commit + refresh: a sessão fecha antes da resposta ser serializada


@app.get("/casas", response_model=list[Casa])
def listar_casas(session: Session = Depends(get_session)):
    return session.exec(select(Casa).order_by(Casa.id)).all()


@app.get("/casas/{id}", response_model=Casa)
def ver_casa(id: int, session: Session = Depends(get_session)):
    return buscar(session, Casa, id)


@app.put("/casas/{id}", response_model=Casa)
def atualizar_casa(id: int, dados: CasaIn, session: Session = Depends(get_session)):
    casa = buscar(session, Casa, id)
    outra = casa_por_nome(session, dados.nome)
    if outra and outra.id != id:
        raise HTTPException(409, "Casa já cadastrada")
    casa.sqlmodel_update(dados.model_dump())
    # mantém o nome da casa nos personagens em sincronia com o novo nome
    for p in personagens_com(session, Personagem.casa_id, id):
        p.casa = casa.nome
        session.add(p)
    return salvar(session, casa)


@app.delete("/casas/{id}", status_code=204)
def remover_casa(id: int, session: Session = Depends(get_session)):
    casa = buscar(session, Casa, id)
    # os personagens continuam existindo, só perdem o vínculo
    for p in personagens_com(session, Personagem.casa_id, id):
        p.casa_id = None
        session.add(p)
    session.delete(casa)
    session.commit()
    return Response(status_code=204)


@app.get("/casas/{id}/personagens", response_model=list[Personagem])
def personagens_da_casa(id: int, session: Session = Depends(get_session)):
    buscar(session, Casa, id)
    return personagens_com(session, Personagem.casa_id, id)
