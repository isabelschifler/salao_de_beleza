# Salão de Beleza: Projeto de Banco de Dados

Projeto acadêmico da disciplina de **Banco de Dados**. O sistema controla o dia a dia de um salão de beleza: quem atende, quem é atendido, quais serviços são feitos, quanto custa e se foi pago.

> **Banco:** `salao_beleza` | **SGBD:** MySQL 8.0.16 ou mais novo (necessário por causa do `CHECK`)

---

## Sumário

1. [Visão geral](#1-visão-geral)
2. [Estrutura dos arquivos](#2-estrutura-dos-arquivos)
3. [Item 1: Modelagem conceitual (MER)](#3-item-1-modelagem-conceitual-mer)
4. [Item 2: Modelo relacional](#4-item-2-modelo-relacional)
5. [Item 3: Normalização](#5-item-3-normalização)
6. [Item 4: Álgebra relacional](#6-item-4-álgebra-relacional)
7. [Item 5: DDL](#7-item-5-ddl)
8. [Item 6: DML](#8-item-6-dml)
9. [Item 7: View](#9-item-7-view)
10. [Item 8: Função e procedimento armazenado](#10-item-8-função-e-procedimento-armazenado)
11. [Item 9: Gatilho (trigger)](#11-item-9-gatilho-trigger)
12. [Item 10: Índice](#12-item-10-índice)
13. [Item 11: Transação e ACID](#13-item-11-transação-e-acid)
14. [Requisito adicional: conexão aplicação-banco (Python)](#14-requisito-adicional-conexão-aplicação-banco-python)
15. [Checklist dos requisitos](#15-checklist-dos-requisitos)
16. [Como executar](#16-como-executar)
17. [Perguntas que podem aparecer na apresentação](#17-perguntas-que-podem-aparecer-na-apresentação)
18. [Glossário](#18-glossário)

---

## 1. Visão geral

O salão precisa responder perguntas simples do dia a dia:

- Quem atende quem, e em que dia e horário?
- Quais serviços foram feitos em cada atendimento, e por quanto?
- O cliente já pagou?
- Quanto cada profissional faturou?

O banco tem **5 entidades** (profissional, cliente, serviço, agendamento, pagamento) e **6 tabelas**. A sexta tabela, `agendamento_servico`, nasce da relação N:M entre agendamento e serviço.

---

## 2. Estrutura dos arquivos

| Arquivo | Conteúdo |
|---|---|
| criação do banco | `CREATE DATABASE salao_beleza` |
| `01` profissional | tabela `profissional` + dados de teste |
| `02` cliente | tabela `cliente` + dados de teste |
| `03` servico | tabela `servico` (catálogo) + dados de teste |
| `04` agendamento | tabela `agendamento` + dados de teste |
| `05` agendamento_servico | tabela de ligação + dados de teste |
| `06` pagamento | tabela `pagamento` + dados de teste |
| `07` requisitos do projeto | itens 2 a 11 (normalização, álgebra, ALTER TABLE, DML, view, função, procedure, trigger, índice, transação) |
| `aplicacao_python/` | aplicação em Python (driver, DAO, consulta parametrizada); ver seção 14 |
| `interface_salao.py` | interface gráfica em Tkinter, em tom rosa; ver seção 14 |

**Ordem de execução:** banco, depois `01` a `06` (nessa ordem, pois as tabelas dependem umas das outras), e por último o `07`.

---

## 3. Item 1: Modelagem conceitual (MER)

O **MER** (Modelo Entidade-Relacionamento) é o desenho que mostra as "coisas" do sistema (entidades), suas informações (atributos) e como se ligam (relacionamentos).

![MER do Salão de Beleza](mer_salao_de_beleza.drawio.png)

> O relacionamento **INCLUI** também tem um atributo próprio: `valor_cobrado`. Ele depende do par (agendamento, serviço), e por isso pertence ao relacionamento, não a uma das entidades.

### Cardinalidades

Cardinalidade responde: "quantos de um lado se ligam a quantos do outro?"

| Relacionamento | Entre | Cardinalidade | Tipo |
|---|---|---|---|
| ATENDE | PROFISSIONAL e AGENDAMENTO | 1:N | uma profissional atende vários agendamentos |
| REALIZA | CLIENTE e AGENDAMENTO | 1:N | uma cliente realiza vários agendamentos |
| GERA | AGENDAMENTO e PAGAMENTO | 1:1 | um agendamento gera no máximo um pagamento |
| INCLUI | AGENDAMENTO e SERVICO | **N:M** | um agendamento tem vários serviços, e um serviço aparece em vários agendamentos |

### Participação

Participação responde: "a entidade é **obrigada** a participar do relacionamento?"

- **Total** (obrigatória): linha **dupla** no desenho.
- **Parcial** (opcional): linha **simples**.

| Relacionamento | Lado | Participação | Motivo |
|---|---|---|---|
| ATENDE | AGENDAMENTO | **Total** | todo agendamento tem uma profissional |
| ATENDE | PROFISSIONAL | Parcial | pode existir profissional sem atendimentos |
| REALIZA | AGENDAMENTO | **Total** | todo agendamento tem uma cliente |
| REALIZA | CLIENTE | Parcial | pode existir cliente que nunca agendou |
| GERA | PAGAMENTO | **Total** | todo pagamento pertence a um agendamento |
| GERA | AGENDAMENTO | Parcial | um agendamento pode ainda não ter pagamento |
| INCLUI | AGENDAMENTO | **Total** | um agendamento precisa ter pelo menos um serviço |
| INCLUI | SERVICO | Parcial | um serviço do catálogo pode nunca ter sido usado |

---

## 4. Item 2: Modelo relacional

O **modelo relacional** é a tradução do MER para tabelas. Aqui aparece quem é **chave primária** (PK, a coluna que identifica cada linha) e **chave estrangeira** (FK, a coluna que aponta para a chave primária de outra tabela).

```
PROFISSIONAL (codigo_profissional [PK], nome, especialidade, email, telefone)

CLIENTE (codigo_cliente [PK], nome, data_nascimento, email, telefone)

SERVICO (codigo_servico [PK], nome, descricao, duracao_minutos, valor)

AGENDAMENTO (codigo_agendamento [PK], data_agendamento, horario, status,
             observacoes,
             codigo_profissional [FK], codigo_cliente [FK])

AGENDAMENTO_SERVICO (codigo_agendamento [PK, FK], codigo_servico [PK, FK],
                     valor_cobrado)

PAGAMENTO (codigo_pagamento [PK], data_pagamento, valor, forma_pagamento,
           status, codigo_agendamento [FK, UNIQUE])
```

### Regras usadas na conversão

1. **Cada entidade virou uma tabela.**
2. **1:N (ATENDE e REALIZA):** a FK vai para o lado do **N** (`agendamento`).
3. **1:1 (GERA):** a FK fica em `pagamento` e recebe `UNIQUE`, para impedir dois pagamentos no mesmo agendamento.
4. **N:M (INCLUI):** vira uma **tabela nova**, `agendamento_servico`. As duas FKs juntas formam a **chave primária composta**, e `valor_cobrado` vira coluna dela.

### De onde veio cada chave estrangeira

| Tabela | FK | Aponta para | Origem |
|---|---|---|---|
| `agendamento` | `codigo_profissional` | `profissional` | ATENDE (1:N) |
| `agendamento` | `codigo_cliente` | `cliente` | REALIZA (1:N) |
| `agendamento_servico` | `codigo_agendamento` | `agendamento` | INCLUI (N:M) |
| `agendamento_servico` | `codigo_servico` | `servico` | INCLUI (N:M) |
| `pagamento` | `codigo_agendamento` | `agendamento` | GERA (1:1) |

---

## 5. Item 3: Normalização

**Normalizar** é organizar as tabelas para não repetir informação e evitar erros. O projeto está na **3ª Forma Normal (3FN)**:

- **1FN:** cada coluna guarda um único valor (nada de listas dentro de uma célula).
- **2FN:** a única chave composta é a de `agendamento_servico`, e `valor_cobrado` depende do par (agendamento, serviço) inteiro.
- **3FN:** em todas as tabelas, cada coluna depende só da chave primária. Por exemplo, o nome da cliente **não** se repete em `agendamento`: fica em `cliente` e é buscado por `JOIN`.

### Decisão de normalização defendida

**Tabela `agendamento_servico`.** O erro a evitar seria guardar os serviços dentro de `agendamento`, em colunas `servico1`, `servico2`, `servico3`. Isso quebra a 1FN: limita a 3 serviços, deixa colunas vazias e complica consultas como "quem fez Manicure?". Com a tabela de ligação, cada serviço é **uma linha**, sem limite e sem desperdício.

**Decisão relacionada:** `valor_cobrado` guarda o **preço do momento**. Se o preço do catálogo (`servico.valor`) mudar, o histórico não muda. Isso é demonstrado no `UPDATE` do item 6.

---

## 6. Item 4: Álgebra relacional

A **álgebra relacional** é a forma matemática de descrever consultas.

| Símbolo | Significa | Equivale a |
|---|---|---|
| σ | seleção | `WHERE` |
| π | projeção | `SELECT` (escolher colunas) |
| ⨝ | junção | `JOIN` |
| γ | agrupamento | `GROUP BY` com `SUM`, `COUNT`... |

### Consulta 1: agenda de um dia

```
π c.nome, a.horario, p.nome, a.status (
  σ a.data_agendamento = '2026-10-05' (
    (Agendamento a ⨝ a.codigo_cliente = c.codigo_cliente Cliente c)
      ⨝ a.codigo_profissional = p.codigo_profissional Profissional p ) )
```

```sql
SELECT c.nome, a.horario, p.nome, a.status
FROM agendamento a
JOIN cliente c      ON a.codigo_cliente = c.codigo_cliente
JOIN profissional p ON a.codigo_profissional = p.codigo_profissional
WHERE a.data_agendamento = '2026-10-05';
```

**Resultado esperado:** Ana Paula | 14:00 | Camila Souza | Concluído

### Consulta 2: receita por profissional, só a partir de 100 (explicada na apresentação)

```
σ receita >= 100 (
  p.codigo_profissional, p.nome γ SUM(asv.valor_cobrado) → receita (
    σ a.status = 'Concluído' (
      (Profissional p ⨝ p.codigo_profissional = a.codigo_profissional Agendamento a)
        ⨝ a.codigo_agendamento = asv.codigo_agendamento AgendamentoServico asv ) ) )
```

**Resultado esperado:** Camila Souza | 140.00

**Explicação passo a passo:**

1. **Junções:** ligam a profissional aos seus agendamentos e aos serviços de cada um. Cada linha vira "profissional + um serviço feito". O agendamento 1 (corte + hidratação) gera 2 linhas.
2. **Seleção (`status = 'Concluído'`):** só atendimento realizado vira receita. Sobram o agendamento 1 (Camila, 80 + 60) e o 2 (Fernanda, 50).
3. **Agrupamento (γ):** soma o `valor_cobrado` por profissional. Camila = 140, Fernanda = 50.
4. **Seleção final (`receita >= 100`):** é o `HAVING`. Vem **depois** do agrupamento porque filtra o resultado da soma. Fernanda sai.

### Consulta 3: clientes com pagamento pendente

```
π c.nome, a.data_agendamento, pg.valor (
  σ pg.status = 'Pendente' (
    (Cliente c ⨝ c.codigo_cliente = a.codigo_cliente Agendamento a)
      ⨝ a.codigo_agendamento = pg.codigo_agendamento Pagamento pg ) )
```

```sql
SELECT c.nome, a.data_agendamento, pg.valor
FROM cliente c
JOIN agendamento a ON a.codigo_cliente = c.codigo_cliente
JOIN pagamento pg  ON pg.codigo_agendamento = a.codigo_agendamento
WHERE pg.status = 'Pendente';
```

**Resultado esperado (dados originais):** Ana Paula | 2026-10-08 | 80.00

---

## 7. Item 5: DDL

**DDL** (Data Definition Language) é a parte do SQL que **define a estrutura**: criar e alterar tabelas.

- **`CREATE TABLE`** (arquivos `01` a `06`): tipos adequados (`INT`, `VARCHAR`, `DATE`, `TIME`, `DECIMAL(10,2)`), `PRIMARY KEY`, `FOREIGN KEY`, `NOT NULL`, `DEFAULT` e `UNIQUE` (em `pagamento.codigo_agendamento`).
- **`ALTER TABLE`** (item 5 do arquivo `08`, rodar **uma vez só**): adiciona as regras de negócio.

| Tabela | Restrição | Regra de negócio |
|---|---|---|
| `cliente` | `UNIQUE (email)` | e-mail não se repete (pode ser vazio) |
| `profissional` | `UNIQUE (email)` | idem |
| `servico` | `CHECK (duracao_minutos > 0)` | duração positiva |
| `servico` | `CHECK (valor >= 0)` | valor não negativo |
| `agendamento` | `CHECK (status IN ('Agendado','Concluído','Cancelado'))` | só 3 status |
| `agendamento_servico` | `CHECK (valor_cobrado >= 0)` | valor não negativo |
| `pagamento` | `CHECK (valor > 0)` | valor positivo |
| `pagamento` | `CHECK (status IN ('Pendente','Pago','Cancelado'))` | só 3 status |
| `pagamento` | `CHECK (forma_pagamento IS NULL OR ... IN ('Pix','Cartão','Dinheiro'))` | formas válidas |
| `pagamento` | `CHECK (status <> 'Pago' OR data_pagamento IS NOT NULL)` | pagamento "Pago" exige data |

---

## 8. Item 6: DML

**DML** (Data Manipulation Language) é a parte do SQL que **mexe nos dados**.

| Comando | Onde está |
|---|---|
| `INSERT` (povoamento) | arquivos `01` a `06` (dados de teste de cada tabela) |
| `INSERT` | novo cliente de teste (item 6) |
| `UPDATE ... WHERE` | sobe o preço de "Corte feminino" para 85,00 e depois volta para 80,00 |
| `DELETE ... WHERE` | remove o cliente de teste (ele não tem agendamentos) |
| `SELECT ... WHERE` | serviços com valor maior que 50 |
| `SELECT ... ORDER BY` | serviços do mais caro para o mais barato |
| `SELECT ... JOIN` | agenda de um dia, ligando 3 tabelas |
| `SELECT` com **subconsulta** | serviços acima da média de preço; clientes com atendimento concluído |
| `SELECT ... GROUP BY / HAVING` | receita por profissional, só a partir de 100 |

**Demonstração importante:** depois do `UPDATE` do preço para 85,00, a consulta mostra que o catálogo está em 85,00, mas o agendamento 1 continua com **80,00** em `valor_cobrado`. Isso prova a decisão de normalização do item 3.

---

## 9. Item 7: View

Uma **view** é uma "consulta salva" que se comporta como uma tabela virtual.

**Contexto:** a recepcionista precisa ver a agenda do dia (cliente, profissional, serviços, total e situação do pagamento), mas **não deve ver nem alterar as tabelas originais**. Por isso ela consulta só a view.

**`vw_agenda_recepcao`:**

- Junta **6 tabelas**.
- `GROUP_CONCAT` lista todos os serviços do atendimento **numa linha só**.
- `COALESCE` mostra `'Sem pagamento'` quando não existe pagamento (por isso o `LEFT JOIN` com `pagamento`).

**Usuário `recepcao`:** criado depois da view, com permissão **apenas de `SELECT` na view**:

```sql
CREATE USER IF NOT EXISTS 'recepcao'@'localhost' IDENTIFIED BY 'senha123';
GRANT SELECT ON salao_beleza.vw_agenda_recepcao TO 'recepcao'@'localhost';
```

> A senha é só para demonstração do trabalho. Em um sistema real, use uma senha forte.

**Exemplo de uso:** listar quem ainda precisa pagar (atendimentos não cancelados com pagamento `Pendente` ou `Sem pagamento`).

---

## 10. Item 8: Função e procedimento armazenado

Uma **função** recebe valores e **devolve um resultado**. Uma **stored procedure** executa uma **sequência de ações** guardada dentro do banco.

### Função `fn_total_agendamento`

**Contexto:** calcular o total de um atendimento, somando o `valor_cobrado` de todos os serviços. Devolve `0` se o agendamento não existir ou não tiver serviços.

```sql
SELECT fn_total_agendamento(1) AS total_ag1;   -- 140.00
SELECT fn_total_agendamento(999) AS inexistente; -- 0.00
```

Valores esperados para os agendamentos 1 a 5: **140, 50, 80, 120 e 55**.

### Procedure `sp_registrar_pagamento`

**Contexto:** registrar o pagamento de um agendamento, seguindo as regras do salão.

**Regras:**

- O agendamento precisa existir e **não** pode estar cancelado.
- Precisa ter serviços.
- Não pode já estar pago.
- Se existe pagamento `Pendente`, ele é **quitado**. Se não existe pagamento, ele é **criado**.
- Tudo dentro de uma **transação**: ou grava certo, ou desfaz tudo (`ROLLBACK` automático em qualquer erro).

```sql
CALL sp_registrar_pagamento(3, 'Pix');     -- quita o pendente (80.00)
CALL sp_registrar_pagamento(4, 'Cartão');  -- cria pagamento novo (120.00)
```

**Casos de erro testáveis:**

| Chamada | Mensagem |
|---|---|
| `CALL sp_registrar_pagamento(3, 'Pix');` (de novo) | Este agendamento já foi pago. |
| `CALL sp_registrar_pagamento(5, 'Pix');` | Agendamento cancelado não pode ser pago. |
| `CALL sp_registrar_pagamento(999, 'Pix');` | Agendamento não encontrado. |

---

## 11. Item 9: Gatilho (trigger)

Um **trigger** é um código que o banco executa **sozinho** quando algo acontece (inserir, alterar, apagar).

**`trg_agendamento_sem_conflito`** (`BEFORE INSERT` em `agendamento`)

**Regra de integridade:** ninguém atende duas pessoas ao mesmo tempo. O trigger impede dois atendimentos da **mesma profissional** no **mesmo dia e horário**. Agendamentos cancelados não contam.

**Demonstração:** a Camila já atende dia 08/10 às 16:00 (agendamento 3). Tentar inserir outro nesse horário gera:

```
ERROR 1644 (45000): Conflito: a profissional já tem atendimento neste dia e horário.
```

No mesmo dia, em horário livre (17:00), o `INSERT` funciona.

---

## 12. Item 10: Índice

Um **índice** funciona como o índice de um livro: o banco acha os dados sem ler tudo.

```sql
CREATE INDEX idx_agendamento_data_horario
    ON agendamento (data_agendamento, horario);
```

**Justificativa:** a agenda da recepção filtra por `data_agendamento` e ordena por `horario`. O índice composto já guarda os agendamentos organizados por (data, horário).

**Demonstração com `EXPLAIN`:**

| Situação | Resultado esperado |
|---|---|
| Sem o índice (`IGNORE INDEX`) | `type = ALL`: lê a tabela inteira |
| Com o índice (`FORCE INDEX`) | `type = ref`, `key = idx_agendamento_data_horario` |

> Com poucas linhas, o ganho de tempo não aparece. O que se mostra é a **mudança no plano** (`ALL` para `ref`), que em tabelas grandes faz muita diferença.

---

## 13. Item 11: Transação e ACID

Uma **transação** agrupa vários comandos para que aconteçam **juntos ou não aconteçam**.

**Contexto:** marcar um atendimento exige duas inserções (o agendamento e seus serviços). Se uma falhar, nenhuma pode ficar gravada.

- **(A) `COMMIT`:** insere o agendamento (15/10, 11:00) com Manicure e Pedicure e grava de forma definitiva. Total esperado na view: **105.00**.
- **(B) `ROLLBACK`:** insere um agendamento de teste, confere que o `COUNT` subiu **+1** (só nesta conexão) e desfaz tudo. O `COUNT` final volta ao valor de antes.

### Propriedades ACID

| Letra | Propriedade | Como aparece no projeto |
|---|---|---|
| **A** | Atomicidade | agendamento e serviços entram juntos ou nenhum entra; no caso (B), o `ROLLBACK` desfaz o agendamento de teste inteiro |
| **C** | Consistência | ao fim do `COMMIT` o banco continua válido: chaves estrangeiras, `CHECK`s e o trigger de conflito continuam respeitados |
| **I** | Isolamento | enquanto a transação não termina, o "+1" no `COUNT` só aparece nesta conexão; outros usuários não veem o agendamento pela metade |
| **D** | Durabilidade | depois do `COMMIT`, os dados ficam gravados mesmo que o servidor desligue em seguida |

---

## 14. Requisito adicional: conexão aplicação-banco (Python)

Até aqui tudo rodava dentro do MySQL. Este requisito mostra uma **aplicação** (programa em Python) conversando com o banco, com **consulta parametrizada** e o padrão **DAO**.

### Estrutura (pasta `aplicacao_python/`)

| Arquivo | Função |
|---|---|
| `requirements.txt` | dependência: o driver `mysql-connector-python` |
| `conexao.py` | abre a conexão (host, usuário e senha vêm de variáveis de ambiente, não do código) |
| `cliente_dao.py` | DAO de `cliente`: inserir, buscar, listar, atualizar e remover |
| `agendamento_dao.py` | DAO de agendamento: usa a view, a função, a procedure e uma transação |
| `main.py` | programa que demonstra tudo |

### Driver

O **driver** é a biblioteca que permite ao programa falar com o MySQL. Aqui, `mysql-connector-python`.

### Consulta parametrizada (prevenção de SQL injection)

**SQL injection** é um ataque em que a pessoa digita comandos SQL num campo para burlar o sistema. A defesa é **nunca colar o texto digitado dentro do SQL**: o valor vai separado, por um marcador `%s`.

```python
# SEGURO: o valor viaja separado do comando
cursor.execute("SELECT * FROM cliente WHERE email = %s", (email,))

# INSEGURO (só para demonstração): o texto vira parte do comando
cursor.execute("SELECT * FROM cliente WHERE email = '" + email + "'")
```

Com o texto `' OR '1'='1`, a versão insegura devolve **todos** os clientes, e a segura devolve **nenhum**, porque trata o texto apenas como um e-mail. O `main.py` mostra os dois lado a lado.

### Padrão DAO (Data Access Object)

Cada DAO é uma classe que concentra **todo o SQL** de uma entidade. O resto do programa chama `clientes.buscar_por_id(1)` sem saber SQL. Vantagens: se uma tabela mudar, só o DAO muda, e o código fica mais fácil de testar.

### Como a aplicação reaproveita o banco

| Método do DAO | Usa | Item |
|---|---|---|
| `listar_agenda_do_dia` | `vw_agenda_recepcao` | 7 |
| `total_do_agendamento` | `fn_total_agendamento` | 8 |
| `registrar_pagamento` | `sp_registrar_pagamento` | 8 |
| `marcar_atendimento` | transação com `COMMIT` e `ROLLBACK`; o trigger barra conflito de horário | 9 e 11 |

### Como rodar (terminal do VS Code)

O terminal do VS Code costuma abrir o **Prompt de Comando (CMD)**. Nele, as variáveis se definem com `set` (sem aspas e sem espaços ao redor do `=`):

```
cd aplicacao_python
pip install -r requirements.txt
set DB_PORT=3307
set DB_PASSWORD=sua_senha
python main.py
```

Se o terminal for o **PowerShell**, troque os `set` por `$env:DB_PORT = "3307"` e `$env:DB_PASSWORD = "sua_senha"`.

| Variável | Para que serve | Padrão |
|---|---|---|
| `DB_PASSWORD` | senha do MySQL (se faltar, o programa pergunta) | nenhum |
| `DB_PORT` | porta do MySQL (use a que aparece no Workbench) | `3306` |
| `DB_HOST` | endereço do servidor | `localhost` |
| `DB_USER` | usuário | `root` |
| `DB_NAME` | nome do banco | `salao_beleza` |

Opções do `main.py`:

```
python main.py             # demonstração segura (não deixa dados novos)
python main.py --marcar    # também marca um atendimento (transação com COMMIT)
python main.py --pagar     # também paga o agendamento 3 (procedure)
```

> Antes de rodar, o banco precisa estar criado e populado (arquivos das tabelas e o de requisitos). As opções `--marcar` e `--pagar` gravam dados e não se repetem: na segunda vez, o trigger barra o conflito de horário e a procedure responde "Este agendamento já foi pago". Esses erros são o comportamento esperado.

### O que a demonstração mostra

| Parte | O que acontece | Resultado esperado |
|---|---|---|
| 1 | CRUD de cliente (insere, busca, atualiza, lista e remove) | cliente criado e removido, banco intacto |
| 2 | SQL injection com o texto `' OR '1'='1` | versão insegura devolve **todos** os clientes; a segura devolve **0** |
| 3 | agenda do dia pela view e total pela função | Ana Paula, Camila Souza, total 140.00 |
| 4 | tentativa de marcar horário já ocupado | erro do trigger: "Conflito: a profissional já tem atendimento neste dia e horário." e `ROLLBACK` |
| 5 (`--marcar`) | marca atendimento com 2 serviços | agendamento criado (`COMMIT`), total 140.00 |
| 6 (`--pagar`) | chama a procedure de pagamento | pagamento registrado, ou erro de regra se já estava pago |

### Problemas comuns

| Mensagem | Causa | Solução |
|---|---|---|
| `WinError 10061` / conexão recusada | MySQL desligado ou porta errada | iniciar o serviço (`services.msc`) e definir `DB_PORT` |
| `Access denied` | senha ou usuário errados | conferir `DB_PASSWORD` e `DB_USER` |
| `Unknown database` | banco ainda não criado | criar o `salao_beleza` e rodar os arquivos |
| `Get-Service`/`$env:` "não é reconhecido" | terminal é o CMD, não o PowerShell | usar `sc query` e `set` no CMD |

### Interface gráfica (Tkinter)

Além do `main.py`, o projeto tem uma **interface com janelas**, o `interface_salao.py`. Ela fica em **um arquivo só**, com tema rosa, e usa o mesmo banco. **Tkinter** é a biblioteca do Python para criar janelas e telas (já vem instalada no Python do Windows).

| Tela | O que faz | O que do banco ela usa |
|---|---|---|
| Início | atalhos, números do salão e os próximos atendimentos | view, consultas de pendências e receita |
| Agenda | lista os atendimentos, filtra por dia e mostra o total ao clicar | view `vw_agenda_recepcao` e função `fn_total_agendamento` |
| Agenda (botão) | registra o pagamento (Pix, Cartão ou Dinheiro) | procedure `sp_registrar_pagamento` |
| Novo atendimento | escolhe cliente, profissional, data, horário e serviços | transação com `COMMIT`/`ROLLBACK`; o trigger barra conflito de horário |
| Clientes | cadastra, edita e remove | `INSERT`, `UPDATE` e `DELETE` parametrizados |
| Pendências | quem ainda precisa pagar e receita por profissional | view e consulta com `GROUP BY` |

**Como rodar** (terminal do VS Code, na pasta do arquivo):

```
pip install mysql-connector-python
set DB_PORT=3307
set DB_PASSWORD=sua_senha
python interface_salao.py
```

As variáveis são as mesmas da tabela acima (`DB_PASSWORD`, `DB_PORT`, `DB_HOST`, `DB_USER`, `DB_NAME`). Se `DB_PASSWORD` não for definida, uma janelinha pergunta a senha. No PowerShell, troque os `set` por `$env:DB_PORT = "3307"` e `$env:DB_PASSWORD = "sua_senha"`.

**Como marcar um atendimento como pago**

1. Abra a tela **Agenda** e clique no atendimento.
2. Clique em **Registrar pagamento** e escolha a forma de pagamento.
3. Confirme. A procedure grava a data de hoje e o valor total, a coluna **Pagamento** passa a mostrar "Pago" e o atendimento sai da tela **Pendências**.

**Cuidados**

- Cada consulta usa parâmetros (`%s`), como nos DAOs: nenhum texto digitado é colado dentro do SQL.
- Os erros do banco aparecem em janelas de aviso. Por exemplo: "Conflito: a profissional já tem atendimento neste dia e horário." (trigger) e "Este agendamento já foi pago." (procedure).
- A interface **não** cancela nem remarca atendimentos, não tem login e não desfaz um pagamento já registrado. Para corrigir um pagamento marcado por engano, use o Workbench: `UPDATE pagamento SET status = 'Pendente', data_pagamento = NULL WHERE codigo_agendamento = 3;` (troque o `3` pelo código do atendimento).
- Marcar atendimento e registrar pagamento **gravam dados de verdade**. Para repetir a demonstração do zero, reinicie o banco.

---

## 15. Checklist dos requisitos

| # | Requisito | Onde está | Situação |
|---|---|---|---|
| 1 | MER (entidades, atributos, relacionamentos, cardinalidades, participação, 1:N e N:M) | seção 3 e desenho no draw.io | Atendido |
| 2 | Modelo relacional com PK e FK | seção 4 | Atendido |
| 3 | Normalização até a 3FN, com justificativa | seção 5 | Atendido |
| 4 | Três consultas em álgebra relacional, uma explicada | seção 6 | Atendido |
| 5 | DDL com tipos, PK, FK, NOT NULL, UNIQUE, CHECK e ALTER TABLE | seção 7 | Atendido |
| 6 | DML: INSERT, UPDATE, DELETE, WHERE, ORDER BY, JOIN, subconsulta, GROUP BY/HAVING | seção 8 | Atendido |
| 7 | View com contexto e código | seção 9 | Atendido |
| 8 | Função e stored procedure | seção 10 | Atendido |
| 9 | Trigger | seção 11 | Atendido |
| 10 | Índice com `EXPLAIN` | seção 12 | Atendido |
| 11 | Transação com `COMMIT`, `ROLLBACK` e ACID | seção 13 | Atendido |
| Adicional | Conexão aplicação-BD (driver, consulta parametrizada, DAO) | seção 14, pasta `aplicacao_python/` | Atendido |
| Extra | Interface gráfica (Tkinter) com view, função, procedure e transação | seção 14, `interface_salao.py` | Atendido |

---

## 16. Como executar

1. Abra o **MySQL Workbench** (ou o cliente `mysql`). Os blocos com `DELIMITER` (função, procedure e trigger) precisam de um deles.
2. Rode a criação do banco: `CREATE DATABASE IF NOT EXISTS salao_beleza;`
3. Rode os arquivos das tabelas **na ordem `01` a `06`**. Cada arquivo de dados de teste deve rodar **uma vez só**: rodar de novo duplica dados ou dá erro de chave duplicada.
4. Rode o arquivo `08`. O `ALTER TABLE` (item 5) também roda **uma vez só**.
5. Se quiser testar do zero, apague o banco com `DROP DATABASE salao_beleza;` e repita os passos.

> **Atenção aos resultados esperados:** eles valem para os **dados originais**. Depois que a procedure paga os agendamentos 3 e 4, alguns resultados mudam. Por exemplo, a consulta 3 da álgebra só mostra a Ana Paula com pendência antes dessa procedure rodar.

---

## 17. Perguntas que podem aparecer na apresentação

**Por que o N:M virou uma tabela?**
Porque uma célula não pode guardar vários serviços (quebraria a 1FN). A tabela `agendamento_servico` guarda um serviço por linha, sem limite, e ainda carrega o `valor_cobrado`.

**Por que `valor_cobrado` e não usar o valor do catálogo?**
Para o histórico não mudar. Se o preço do corte subir hoje, os atendimentos de ontem continuam com o valor que foi cobrado na época.

**O `pagamento.valor` não é calculável? Isso não fere a 3FN?**
Ele registra o valor **efetivamente cobrado** naquele momento (por exemplo, com desconto). Hoje a procedure o preenche com o total dos serviços.

**O trigger cobre alteração de horário?**
Hoje ele atua só no `INSERT`. Um `BEFORE UPDATE` com a mesma lógica fecharia essa brecha (melhoria possível).

**O índice ajuda com poucas linhas?**
No tempo, não. O que se demonstra é a mudança do `EXPLAIN` de `ALL` (lê tudo) para `ref` (usa o índice).

**Como a aplicação evita SQL injection?**
Todas as consultas usam parâmetros (`%s`): o valor vai separado do comando, então o banco o trata sempre como dado. O `main.py` mostra a versão insegura e a segura lado a lado.

**Por que usar DAO?**
Para concentrar o SQL em um só lugar. O resto do programa não precisa saber SQL, e uma mudança na tabela afeta só o DAO.

**Como a interface registra um pagamento?**
Ela chama a procedure `sp_registrar_pagamento`, que valida as regras (existe, não está cancelado, ainda não foi pago) e grava tudo numa transação. Se uma regra for violada, a mensagem do banco aparece numa janela de aviso.

**O `ROLLBACK` desfaz o número do ID?**
Os dados são desfeitos, mas o contador do `AUTO_INCREMENT` não volta. O próximo agendamento pode "pular" um número, e isso é normal.

---

## 18. Glossário

| Termo | Significado simples |
|---|---|
| **Entidade** | uma "coisa" do sistema (cliente, serviço...) |
| **Atributo** | uma informação da entidade (nome, valor...) |
| **Relacionamento** | como duas entidades se ligam |
| **Cardinalidade** | quantos de um lado se ligam a quantos do outro (1:1, 1:N, N:M) |
| **Participação** | se a entidade é obrigada (total) ou não (parcial) a participar do relacionamento |
| **Chave primária (PK)** | coluna que identifica cada linha de forma única |
| **Chave estrangeira (FK)** | coluna que aponta para a chave primária de outra tabela |
| **Normalização** | organizar as tabelas para não repetir informação |
| **View** | consulta salva que funciona como tabela virtual |
| **Stored procedure** | sequência de comandos guardada no banco |
| **Trigger** | código que roda sozinho quando algo acontece na tabela |
| **Índice** | estrutura que acelera buscas, como o índice de um livro |
| **Transação** | grupo de comandos que acontecem juntos ou não acontecem |
| **ACID** | as 4 garantias de uma transação: Atomicidade, Consistência, Isolamento e Durabilidade |
| **Driver** | biblioteca que permite a um programa conversar com o banco |
| **Consulta parametrizada** | SQL com marcadores (`%s`) em que os valores vão separados, evitando SQL injection |
| **SQL injection** | ataque que usa um campo de texto para inserir comandos SQL |
| **DAO** | classe que concentra o acesso ao banco de uma entidade |
| **Tkinter** | biblioteca do Python para criar janelas e telas |
