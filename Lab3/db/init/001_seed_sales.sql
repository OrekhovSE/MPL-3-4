CREATE TABLE IF NOT EXISTS sales (
    sale_date DATE NOT NULL,
    product TEXT NOT NULL,
    region TEXT NOT NULL,
    revenue NUMERIC(12, 2) NOT NULL CHECK (revenue >= 0),
    qty INTEGER NOT NULL CHECK (qty >= 0)
);

INSERT INTO sales (sale_date, product, region, revenue, qty) VALUES
('2026-01-01', 'Laptop', 'North', 12500.00, 5),
('2026-01-01', 'Phone', 'South', 8200.00, 10),
('2026-01-02', 'Tablet', 'West', 4100.00, 8),
('2026-01-02', 'Headphones', 'East', 1950.00, 15),
('2026-01-03', 'Laptop', 'West', 9800.00, 4),
('2026-01-03', 'Phone', 'North', 9300.00, 11),
('2026-01-04', 'Tablet', 'South', 3600.00, 7),
('2026-01-04', 'Headphones', 'North', 2100.00, 18),
('2026-01-05', 'Laptop', 'East', 11000.00, 5),
('2026-01-05', 'Phone', 'West', 8800.00, 9),
('2026-01-06', 'Tablet', 'North', 3950.00, 8),
('2026-01-06', 'Headphones', 'South', 1750.00, 14),
('2026-01-07', 'Laptop', 'South', 13200.00, 6),
('2026-01-07', 'Phone', 'East', 9100.00, 10),
('2026-01-08', 'Tablet', 'East', 4200.00, 9),
('2026-01-08', 'Headphones', 'West', 2050.00, 16),
('2026-01-09', 'Laptop', 'North', 12100.00, 5),
('2026-01-09', 'Phone', 'South', 8450.00, 9),
('2026-01-10', 'Tablet', 'West', 4350.00, 10),
('2026-01-10', 'Headphones', 'East', 1990.00, 15),
('2026-01-11', 'Laptop', 'West', 11700.00, 5),
('2026-01-11', 'Phone', 'North', 9600.00, 12),
('2026-01-12', 'Tablet', 'South', 3750.00, 7),
('2026-01-12', 'Headphones', 'North', 2150.00, 17);
