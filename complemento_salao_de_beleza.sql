
USE salao_beleza;

-- =====================================================================
-- ITEM 4 - SQL EXECUTÁVEL DAS 3 CONSULTAS
-- =====================================================================

-- CONSULTA 1: agenda de um dia
-- ÁLGEBRA:
--   π c.nome, a.horario, p.nome, a.status (
--     σ a.data_agendamento = '2026-10-05' (
--       (Agendamento a ⨝ a.codigo_cliente = c.codigo_cliente Cliente c)
--         ⨝ a.codigo_profissional = p.codigo_profissional Profissional p ) )

-- Esperado: Ana Paula | 14:00:00 | Camila Souza | Concluído
SELECT c.nome, a.horario, p.nome, a.status
FROM agendamento a
JOIN cliente c      ON a.codigo_cliente = c.codigo_cliente
JOIN profissional p ON a.codigo_profissional = p.codigo_profissional
WHERE a.data_agendamento = '2026-10-05';

-- CONSULTA 2: receita por profissional, só a partir de 100 (EXPLICADA)
-- ÁLGEBRA:
--   σ receita >= 100 (
--     p.codigo_profissional, p.nome γ SUM(asv.valor_cobrado) → receita (
--       σ a.status = 'Concluído' (
--         (Profissional p ⨝ p.codigo_profissional = a.codigo_profissional Agendamento a)
--           ⨝ a.codigo_agendamento = asv.codigo_agendamento AgendamentoServico asv ) ) )

-- Esperado: Camila Souza | 140.00
SELECT p.codigo_profissional, p.nome, SUM(asv.valor_cobrado) AS receita
FROM profissional p
JOIN agendamento a           ON a.codigo_profissional = p.codigo_profissional
JOIN agendamento_servico asv ON asv.codigo_agendamento = a.codigo_agendamento
WHERE a.status = 'Concluído'
GROUP BY p.codigo_profissional, p.nome
HAVING SUM(asv.valor_cobrado) >= 100;

-- CONSULTA 3: clientes com pagamento pendente
-- ÁLGEBRA:
--   π c.nome, a.data_agendamento, pg.valor (
--     σ pg.status = 'Pendente' (
--       (Cliente c ⨝ c.codigo_cliente = a.codigo_cliente Agendamento a)
--         ⨝ a.codigo_agendamento = pg.codigo_agendamento Pagamento pg ) )

-- Esperado (dados originais): Ana Paula | 2026-10-07 | 80.00
SELECT c.nome, a.data_agendamento, pg.valor
FROM cliente c
JOIN agendamento a ON a.codigo_cliente = c.codigo_cliente
JOIN pagamento pg  ON pg.codigo_agendamento = a.codigo_agendamento
WHERE pg.status = 'Pendente';

-- =====================================================================
-- ITEM 5 - DDL: ALTER TABLE (UNIQUE e CHECK = regras de negócio)
-- =====================================================================

--   ADD CONSTRAINT = adicionar restrição
-- UNIQUE: o valor não pode se repetir na tabela.
-- CHECK: o valor precisa passar numa condição.

ALTER TABLE cliente
    ADD CONSTRAINT uq_cliente_email UNIQUE (email);  -- duas clientes com o mesmo e-mail

 -- INSERT INTO cliente (nome, email) VALUES ('Teste', 'ana@email.com');
 
ALTER TABLE profissional
    ADD CONSTRAINT uq_profissional_email UNIQUE (email);   -- duas profissionais com o mesmo e-mail

-- Serviço precisa ter duração positiva e valor não negativo
ALTER TABLE servico
    ADD CONSTRAINT chk_servico_duracao CHECK (duracao_minutos > 0),
    ADD CONSTRAINT chk_servico_valor   CHECK (valor >= 0);

-- Agendamento só pode ter um dos três status do salão
ALTER TABLE agendamento
    ADD CONSTRAINT chk_agendamento_status
    CHECK (status IN ('Agendado', 'Concluído', 'Cancelado'));

ALTER TABLE agendamento_servico
    ADD CONSTRAINT chk_as_valor CHECK (valor_cobrado >= 0);

-- Pagamento: valor positivo, status e forma válidos,
ALTER TABLE pagamento
    ADD CONSTRAINT chk_pagamento_valor  CHECK (valor > 0),
    ADD CONSTRAINT chk_pagamento_status CHECK (status IN ('Pendente', 'Pago', 'Cancelado')),
    ADD CONSTRAINT chk_pagamento_forma  CHECK (forma_pagamento IS NULL
                                               OR forma_pagamento IN ('Pix', 'Cartão', 'Dinheiro')),
    ADD CONSTRAINT chk_pagamento_data   CHECK (status <> 'Pago' OR data_pagamento IS NOT NULL);  -- se estiver marcado como pago a data precisar estar preenchida

-- =====================================================================
-- ITEM 6 - DML - INSERT, UPDATE, DELETE e SELECTs
-- =====================================================================

-- INSERT: novo cliente
INSERT INTO cliente (nome, data_nascimento, email, telefone)
VALUES ('Cliente Teste', '1999-01-15', 'teste@email.com', '(47) 98888-9999');

-- UPDATE com WHERE: o preço do catálogo sobe...
UPDATE servico SET valor = 85.00 WHERE nome = 'Corte feminino';

-- ...mas o que já foi cobrado no passado continua 80.00 (valor_cobrado)
SELECT s.nome, s.valor AS preco_atual_catalogo, asv.valor_cobrado AS cobrado_no_agendamento_1
FROM servico s
JOIN agendamento_servico asv ON asv.codigo_servico = s.codigo_servico
WHERE asv.codigo_agendamento = 1 AND s.nome = 'Corte feminino';

-- voltando o preço ao original
UPDATE servico SET valor = 80.00 WHERE nome = 'Corte feminino';

-- DELETE com WHERE: remove o cliente de teste (ele não tem agendamentos)
DELETE FROM cliente WHERE email = 'teste@email.com';

-- SELECT com WHERE
SELECT nome, duracao_minutos, valor
FROM servico
WHERE valor > 50;

-- SELECT com ORDER BY
SELECT nome, valor
FROM servico
ORDER BY valor DESC;

-- SELECT com JOIN (agenda de um dia)
SELECT c.nome AS cliente, a.horario, p.nome AS profissional, a.status
FROM agendamento a
JOIN cliente c      ON a.codigo_cliente = c.codigo_cliente
JOIN profissional p ON a.codigo_profissional = p.codigo_profissional
WHERE a.data_agendamento = '2026-10-05'
ORDER BY a.horario;

-- SELECT com SUBCONSULTA: serviços mais caros que a média do catálogo
SELECT nome, valor
FROM servico
WHERE valor > (SELECT AVG(valor) FROM servico);

-- SELECT com SUBCONSULTA: clientes que já tiveram atendimento concluído
SELECT nome
FROM cliente
WHERE codigo_cliente IN (SELECT codigo_cliente
                         FROM agendamento
                         WHERE status = 'Concluído');

-- SELECT com GROUP BY e HAVING: receita por profissional (só >= 100)
SELECT p.nome AS profissional,
       COUNT(DISTINCT a.codigo_agendamento) AS atendimentos,
       SUM(asv.valor_cobrado)               AS receita
FROM profissional p
JOIN agendamento a           ON a.codigo_profissional = p.codigo_profissional
JOIN agendamento_servico asv ON asv.codigo_agendamento = a.codigo_agendamento
WHERE a.status = 'Concluído'
GROUP BY p.codigo_profissional, p.nome
HAVING SUM(asv.valor_cobrado) >= 100;

-- =====================================================================
-- ITEM 7 - VIEW: vw_agenda_recepcao + usuário da recepção
-- Contexto: a recepcionista precisa ver a agenda do dia (cliente,
-- profissional, serviços, total e situação do pagamento), mas não deve
-- ver nem alterar as tabelas originais. Por isso ela consulta só a view.
-- =====================================================================

-- Criação da view (junta 6 tabelas)

CREATE OR REPLACE VIEW vw_agenda_recepcao AS  -- criação da view
SELECT a.codigo_agendamento,                                                         -- colunas q ela ira mostrar
       a.data_agendamento,                                                            -- colunas q ela ira mostrar
       a.horario,                                                                  -- colunas q ela ira mostrar
       c.nome                                   AS cliente,                         -- colunas q ela ira mostrar
       p.nome                                   AS profissional,                    -- colunas q ela ira mostrar
       GROUP_CONCAT(s.nome ORDER BY s.nome SEPARATOR ', ') AS servicos,       -- com o order by vai juntar o nome de dois serviços numa linha so
       SUM(asv.valor_cobrado)                   AS total_atendimento,   -- Soma o valor cobrado de todos os serviços do atendimento
       a.status                                 AS status_agendamento,
       COALESCE(pg.status, 'Sem pagamento')     AS status_pagamento          -- se tiver vazio o pagamento, devolve ''sem pagamento'
FROM agendamento a
JOIN cliente c               ON a.codigo_cliente = c.codigo_cliente                -- cada ON Diz qual chave estrangeira liga as duas tabelas.
JOIN profissional p          ON a.codigo_profissional = p.codigo_profissional
JOIN agendamento_servico asv ON a.codigo_agendamento = asv.codigo_agendamento
JOIN servico s               ON asv.codigo_servico = s.codigo_servico
LEFT JOIN pagamento pg       ON a.codigo_agendamento = pg.codigo_agendamento          -- mantem o agendamento msm sem o pagamento, sem o LEFT os agndmt não pgs nao apareceriam
GROUP BY a.codigo_agendamento, a.data_agendamento, a.horario,                       -- lista todas as colunas que aparecem no SELECT
         c.nome, p.nome, a.status, pg.status;

-- Usuário da recepção: só pode consultar a view, nenhuma tabela original.

CREATE USER IF NOT EXISTS 'recepcao'@'localhost' IDENTIFIED BY 'senha123';      -- cria um usuario recepção
GRANT SELECT ON salao_beleza.vw_agenda_recepcao TO 'recepcao'@'localhost';   -- da a permissao para ler a view
FLUSH PRIVILEGES;                                                               -- Manda o MySQL recarregar as permissões

-- Testando a view
SELECT * FROM vw_agenda_recepcao;

-- Quem ainda precisa pagar (atendimentos que não foram cancelados)
SELECT codigo_agendamento, data_agendamento, cliente,
       total_atendimento, status_pagamento
FROM vw_agenda_recepcao
WHERE status_agendamento <> 'Cancelado'
  AND status_pagamento IN ('Pendente', 'Sem pagamento')
ORDER BY data_agendamento;                                  -- serve para ordenar os resultados pela data do agendamento, por padrao crescente

-- =====================================================================
-- ITEM 8 - FUNCTION - total de um agendamento
-- =====================================================================
DROP FUNCTION IF EXISTS fn_total_agendamento;

DELIMITER $$
CREATE FUNCTION fn_total_agendamento(p_codigo_agendamento INT)
RETURNS DECIMAL(10,2)
READS SQL DATA
BEGIN
    DECLARE v_total DECIMAL(10,2);

    SELECT COALESCE(SUM(valor_cobrado), 0)   -- soma o valor cobrado de todos os servicos -- o coalsce se nao tiver nenhum atendimento ai devolve 0
      INTO v_total
      FROM agendamento_servico
     WHERE codigo_agendamento = p_codigo_agendamento;

    RETURN v_total;
END$$
DELIMITER ;

-- PARA executar
SELECT fn_total_agendamento(1) AS total_ag1;
SELECT codigo_agendamento, fn_total_agendamento(codigo_agendamento) AS total
FROM agendamento;
SELECT fn_total_agendamento(999) AS inexistente;

-- =====================================================================
-- ITEM 8 - PROCEDURE 
-- =====================================================================
DROP PROCEDURE IF EXISTS sp_registrar_pagamento;

DELIMITER $$
CREATE PROCEDURE sp_registrar_pagamento(
    IN p_codigo_agendamento INT,                   -- qual agendamento sera pago 
    IN p_forma_pagamento    VARCHAR(30)              -- e qual a forma de pagamento
)
BEGIN
    DECLARE v_total      DECIMAL(10,2);
    DECLARE v_status_ag  VARCHAR(20);
    DECLARE v_status_pag VARCHAR(20);

    -- Qualquer erro: desfaz tudo e repassa o erro para quem chamou
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT status INTO v_status_ag               -- Busca o status do agendamento.
      FROM agendamento
     WHERE codigo_agendamento = p_codigo_agendamento
       FOR UPDATE;

    IF v_status_ag IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Agendamento não encontrado.';
    ELSEIF v_status_ag = 'Cancelado' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Agendamento cancelado não pode ser pago.';
    END IF;

    SET v_total = fn_total_agendamento(p_codigo_agendamento);         -- reaproveita  a funcao, calculadando e se o total for zero = nao tem servico
    IF v_total <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Agendamento sem serviços.';
    END IF;

    SELECT status INTO v_status_pag          -- Ver se já existe pagamento
      FROM pagamento
     WHERE codigo_agendamento = p_codigo_agendamento
       FOR UPDATE;

    IF v_status_pag IS NULL THEN
        INSERT INTO pagamento (data_pagamento, valor, forma_pagamento, status, codigo_agendamento)
        VALUES (CURDATE(), v_total, p_forma_pagamento, 'Pago', p_codigo_agendamento);         -- Não existia pagamento: cria um novo, já como "Pago", com a data de hoje (CURDATE()) e o total.
    ELSEIF v_status_pag = 'Pago' THEN                                                           -- Já estava pago: recusa, para não cobrar duas vezes.
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Este agendamento já foi pago.';
    ELSE
        UPDATE pagamento                                            -- Existia um pagamento pendente: atualiza esse pagamento para "Pago", com data, valor e forma. O WHERE garante que só aquela linha muda.
           SET data_pagamento  = CURDATE(),
               valor           = v_total,
               forma_pagamento = p_forma_pagamento,
               status          = 'Pago'
         WHERE codigo_agendamento = p_codigo_agendamento;
    END IF;

    COMMIT;

    SELECT * FROM pagamento WHERE codigo_agendamento = p_codigo_agendamento;          -- Mostra o pagamento que ficou registrado
END$$
DELIMITER ;

-- Como executar:
-- Agendamento 3 tinha pagamento Pendente -> vira Pago, valor 80.00, data de hoje
CALL sp_registrar_pagamento(3, 'Pix');
-- Agendamento 4 não tinha pagamento -> cria um novo, valor 120.00, status Pago
CALL sp_registrar_pagamento(4, 'Cartão');

-- Casos de erro (descomente UM por vez; o erro é o resultado esperado):
-- CALL sp_registrar_pagamento(3, 'Pix');   -- Este agendamento já foi pago.
-- CALL sp_registrar_pagamento(5, 'Pix');   -- Agendamento cancelado não pode ser pago.
-- CALL sp_registrar_pagamento(999, 'Pix'); -- Agendamento não encontrado.

-- =====================================================================
-- ITEM 9 - TRIGGER 
-- =====================================================================
DROP TRIGGER IF EXISTS trg_agendamento_sem_conflito;

DELIMITER $$
CREATE TRIGGER trg_agendamento_sem_conflito
BEFORE INSERT ON agendamento               -- dispara: antes de cada INSERT na tabela agendamento
FOR EACH ROW             -- dispara uma vez para cada linha inserida
BEGIN
    IF NEW.status <> 'Cancelado' AND EXISTS (        -- novo agendamento se for diferente de cancelado
        SELECT 1          -- se encontrou algm linha 
          FROM agendamento
         WHERE codigo_profissional = NEW.codigo_profissional  -- procura os dados iguais para ver se conflita
           AND data_agendamento    = NEW.data_agendamento
           AND horario             = NEW.horario
           AND status <> 'Cancelado'
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Conflito: a profissional já tem atendimento neste dia e horário.';
    END IF;
END$$
DELIMITER ;

-- Demonstração (descomente): Camila já atende dia 08/10 às 16:00 (agendamento 3)
-- INSERT INTO agendamento (data_agendamento, horario, status, codigo_profissional, codigo_cliente)
-- VALUES ('2026-10-08', '16:00:00', 'Agendado', 1, 2);


-- Mesmo dia, horário livre: funciona (e depois removemos o teste)
INSERT INTO agendamento (data_agendamento, horario, status, observacoes, codigo_profissional, codigo_cliente)
VALUES ('2026-10-08', '17:00:00', 'Agendado', 'Teste do trigger', 1, 2);
DELETE FROM agendamento WHERE observacoes = 'Teste do trigger';

-- =====================================================================
-- ITEM 10 - ÍNDICE
-- =====================================================================
CREATE INDEX idx_agendamento_data_horario
    ON agendamento (data_agendamento, horario);

-- ANTES (ignorando o índice): esperado type = ALL (lê a tabela toda)
EXPLAIN SELECT codigo_agendamento, horario, status
FROM agendamento IGNORE INDEX (idx_agendamento_data_horario)
WHERE data_agendamento = '2026-10-05'
ORDER BY horario;

-- DEPOIS (usando o índice): esperado type = ref, key = idx_agendamento_data_horario
EXPLAIN SELECT codigo_agendamento, horario, status
FROM agendamento FORCE INDEX (idx_agendamento_data_horario)
WHERE data_agendamento = '2026-10-05'
ORDER BY horario;

-- =====================================================================
-- ITEM 11 - TRANSAÇÃO - Ela é como uma compra: ou o pedido inteiro é concluído, ou nada é cobrado.
-- =====================================================================

-- (A) COMMIT: tudo deu certo, grava de forma definitiva
START TRANSACTION;  -- abre a transação 

INSERT INTO agendamento (data_agendamento, horario, status, observacoes, codigo_profissional, codigo_cliente)
VALUES ('2026-10-15', '11:00:00', 'Agendado', 'Manicure e pedicure', 2, 4);   -- cria o agendamento

SET @novo = LAST_INSERT_ID();

-- copia o preço atual de cada serviço para valor_cobrado
INSERT INTO agendamento_servico (codigo_agendamento, codigo_servico, valor_cobrado)  -- Insere uma linha para cada serviço (3 = Manicure, 4 = Pedicure), copiando o preço atual do catálogo para valor_cobrado
SELECT @novo, codigo_servico, valor
FROM servico
WHERE codigo_servico IN (3, 4);

COMMIT;

SELECT * FROM vw_agenda_recepcao WHERE codigo_agendamento = @novo;  -- total esperado: 105.00

-- (B) ROLLBACK: desistiu (ou deu erro), desfaz tudo  -- simulando que uma pessoa tenha desistido e precise ser retirado
SELECT COUNT(*) AS agendamentos_antes FROM agendamento;

START TRANSACTION;

INSERT INTO agendamento (data_agendamento, horario, status, observacoes, codigo_profissional, codigo_cliente)
VALUES ('2026-10-16', '09:30:00', 'Agendado', 'Teste de rollback', 3, 2);  -- Abre uma nova transação e grava um agendamento de teste com um serviço (Limpeza de pele).

INSERT INTO agendamento_servico (codigo_agendamento, codigo_servico, valor_cobrado)
VALUES (LAST_INSERT_ID(), 5, 120.00);

SELECT COUNT(*) AS agendamentos_dentro_da_transacao FROM agendamento;  -- +1 (só nesta conexão)

ROLLBACK;

SELECT COUNT(*) AS agendamentos_depois FROM agendamento;  -- igual ao "antes"