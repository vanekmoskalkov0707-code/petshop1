CREATE TABLE IF NOT EXISTS products (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(255) NOT NULL,
    description TEXT,
    price       NUMERIC(10, 2) NOT NULL,
    created_at  TIMESTAMP DEFAULT NOW()
);

INSERT INTO products (name, description, price) VALUES
    ('Ноутбук',     'Мощный ноутбук для работы',   75000.00),
    ('Мышь',        'Беспроводная мышь',            1500.00),
    ('Клавиатура',  'Механическая клавиатура',       5000.00),
    ('Монитор',     '27-дюймовый монитор',          25000.00),
    ('Наушники',    'Наушники с шумоподавлением',    8000.00);