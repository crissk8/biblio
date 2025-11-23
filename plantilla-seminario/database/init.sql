-- Script de inicialización de la base de datos
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Tabla de usuarios
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'estudiante',
    hashed_password VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabla de libros
CREATE TABLE IF NOT EXISTS books (
    id SERIAL PRIMARY KEY,
    isbn VARCHAR(20) UNIQUE,
    title VARCHAR(255) NOT NULL,
    author VARCHAR(255) NOT NULL,
    category VARCHAR(100),
    publication_year INTEGER,
    publisher VARCHAR(255),
    available_copies INTEGER DEFAULT 1,
    total_copies INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabla de préstamos
CREATE TABLE IF NOT EXISTS loans (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    book_id INTEGER REFERENCES books(id),
    loan_date DATE NOT NULL,
    due_date DATE NOT NULL,
    return_date DATE,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tabla de reservas
CREATE TABLE IF NOT EXISTS reservations (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    book_id INTEGER REFERENCES books(id),
    reservation_date DATE NOT NULL,
    expiration_date DATE NOT NULL,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insertar datos de ejemplo
INSERT INTO users (username, email, full_name, role, hashed_password) VALUES
('admin', 'admin@biblioteca.edu', 'Administrador del Sistema', 'admin', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/Lewd5g5c2tVpi5JOe'), -- password: admin123
('profesor1', 'profesor1@universidad.edu', 'Juan Pérez', 'profesor', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/Lewd5g5c2tVpi5JOe'), -- password: prof123
('estudiante1', 'estudiante1@universidad.edu', 'María García', 'estudiante', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/Lewd5g5c2tVpi5JOe') -- password: est123
ON CONFLICT (username) DO NOTHING;

INSERT INTO books (isbn, title, author, category, publication_year, publisher, available_copies, total_copies) VALUES
('978-0123456789', 'Cien años de soledad', 'Gabriel García Márquez', 'Literatura', 1967, 'Editorial Sudamericana', 3, 5),
('978-0987654321', 'Don Quijote de la Mancha', 'Miguel de Cervantes', 'Clásicos', 1605, 'Francisco de Robles', 2, 3),
('978-1122334455', 'Física Universitaria', 'Sears Zemansky', 'Ciencia', 2016, 'Pearson', 5, 8),
('978-5544778899', 'Introducción a la Programación', 'Luis Joyanes', 'Tecnología', 2018, 'McGraw-Hill', 4, 6),
('978-6677889900', 'Historia del Arte', 'E. H. Gombrich', 'Arte', 1950, 'Phaidon Press', 1, 2)
ON CONFLICT (isbn) DO NOTHING;