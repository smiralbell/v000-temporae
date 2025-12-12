-- Crear tabla company_settings para información de empresa necesaria para análisis
-- Ejecutar en PostgreSQL: psql -U tu_usuario -d tu_base_de_datos -f create_company_settings.sql

CREATE TABLE IF NOT EXISTS company_settings (
    tenant_id UUID PRIMARY KEY,
    objetivo TEXT NOT NULL,
    departamentos TEXT[] NOT NULL,
    num_empleados INTEGER NOT NULL,
    sector VARCHAR(255),
    pais VARCHAR(100),
    tamano_empresa VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
    CONSTRAINT fk_company_settings_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- Crear índice para búsquedas rápidas
CREATE INDEX IF NOT EXISTS idx_company_settings_tenant_id ON company_settings(tenant_id);

-- Comentarios en las columnas
COMMENT ON TABLE company_settings IS 'Configuración de información de empresa necesaria para análisis';
COMMENT ON COLUMN company_settings.tenant_id IS 'ID del tenant (clave primaria y foránea)';
COMMENT ON COLUMN company_settings.objetivo IS 'Objetivo principal de la empresa';
COMMENT ON COLUMN company_settings.departamentos IS 'Array de departamentos de la empresa';
COMMENT ON COLUMN company_settings.num_empleados IS 'Número de empleados';
COMMENT ON COLUMN company_settings.sector IS 'Sector de la empresa (opcional)';
COMMENT ON COLUMN company_settings.pais IS 'País de la empresa (opcional)';
COMMENT ON COLUMN company_settings.tamano_empresa IS 'Tamaño: startup, pequeña, mediana, grande (opcional)';
