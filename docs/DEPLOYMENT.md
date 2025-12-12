# Despliegue

## Local (Desarrollo)

### 1. Instalar dependencias

```bash
# Backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

# Frontend
cd frontend
npm install
```

### 2. Configurar .env

```bash
cp env.example .env
# Editar con tus valores
```

### 3. Iniciar servicios Docker

```bash
docker-compose up -d
```

Servicios incluidos:
- PostgreSQL (puerto 5432)
- Qdrant (puerto 6333)
- Redis (puerto 6379)

### 4. Migraciones

```bash
alembic upgrade head
python scripts/utils/create_admin.py
```

### 5. Iniciar aplicación

**Backend:**
```bash
uvicorn backend.src.api.main:app --reload
```

**Frontend:**
```bash
cd frontend
npm run dev
```

**URLs:**
- Frontend: http://localhost:5173
- API: http://localhost:8000
- Docs: http://localhost:8000/docs
- Qdrant: http://localhost:6333/dashboard

---

## VPS (Producción)

### 1. Preparar servidor

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install python3.11 python3.11-venv nginx certbot

# Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
```

### 2. Clonar y configurar

```bash
git clone <repo-url> /opt/pipeshub
cd /opt/pipeshub

python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp env.example .env
nano .env  # Configurar para producción
```

### 3. Iniciar servicios

```bash
docker-compose up -d
alembic upgrade head
python scripts/utils/create_admin.py
```

### 4. Systemd service

Crear `/etc/systemd/system/pipeshub.service`:

```ini
[Unit]
Description=PipesHub Backend
After=network.target

[Service]
Type=simple
User=pipeshub
WorkingDirectory=/opt/pipeshub
Environment="PATH=/opt/pipeshub/venv/bin"
ExecStart=/opt/pipeshub/venv/bin/uvicorn backend.src.api.main:app --host 0.0.0.0 --port 8000 --workers 4
Restart=always

[Install]
WantedBy=multi-user.target
```

Iniciar:
```bash
sudo systemctl enable pipeshub
sudo systemctl start pipeshub
```

### 5. Nginx

Crear `/etc/nginx/sites-available/pipeshub`:

```nginx
server {
    listen 80;
    server_name api.example.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name api.example.com;
    
    ssl_certificate /etc/letsencrypt/live/api.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.example.com/privkey.pem;
    
    client_max_body_size 100M;
    
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Activar:
```bash
sudo ln -s /etc/nginx/sites-available/pipeshub /etc/nginx/sites-enabled/
sudo certbot --nginx -d api.example.com
sudo systemctl reload nginx
```

---

## Docker Compose (Producción)

Modificar `docker-compose.yml` para producción:

```yaml
version: '3.8'

services:
  backend:
    build: .
    ports:
      - "8000:8000"
    env_file: .env
    depends_on:
      - postgres
      - qdrant
      - redis

  postgres:
    image: postgres:15-alpine
    volumes:
      - postgres_data:/var/lib/postgresql/data
    environment:
      POSTGRES_PASSWORD: ${DB_PASSWORD}

  qdrant:
    image: qdrant/qdrant:latest
    volumes:
      - qdrant_data:/qdrant/storage

  redis:
    image: redis:7-alpine
    volumes:
      - redis_data:/data

volumes:
  postgres_data:
  qdrant_data:
  redis_data:
```

Iniciar:
```bash
docker-compose up -d
```

---

## Backups

### PostgreSQL

Backup manual:
```bash
docker exec pipeshub_postgres pg_dump -U pipeshub pipeshub | gzip > backup_$(date +%Y%m%d).sql.gz
```

Backup automático (cron):
```bash
# /usr/local/bin/backup-pipeshub.sh
docker exec pipeshub_postgres pg_dump -U pipeshub pipeshub | gzip > /backups/postgres_$(date +%Y%m%d).sql.gz

# Cron: Diario a las 2 AM
0 2 * * * /usr/local/bin/backup-pipeshub.sh
```

Restaurar:
```bash
gunzip < backup_20250125.sql.gz | docker exec -i pipeshub_postgres psql -U pipeshub pipeshub
```

### Qdrant

```bash
# Backup de volumen
docker run --rm -v pipeshub_qdrant_data:/source -v /backups:/backup alpine tar czf /backup/qdrant_$(date +%Y%m%d).tar.gz -C /source .
```

---

## Monitoreo

### Logs

```bash
# Backend
tail -f logs/backend.log

# Docker
docker-compose logs -f

# Systemd
sudo journalctl -u pipeshub -f
```

### Health Check

```bash
curl http://localhost:8000/health
```

---

## Escalado

### Múltiples Workers

```bash
# Systemd
ExecStart=.../uvicorn ... --workers 8

# Workers recomendados: (2 x CPU cores) + 1
```

### Load Balancing (Nginx)

```nginx
upstream backend {
    server backend1:8000;
    server backend2:8000;
    server backend3:8000;
}
```

---

**Última actualización**: 2025-01-XX
