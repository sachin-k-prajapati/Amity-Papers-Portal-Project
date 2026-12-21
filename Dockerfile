FROM node:22-alpine AS assets
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY tailwind.config.js postcss.config.js ./
COPY templates ./templates
COPY static ./static
RUN npm run build-css-prod

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=assets /app/static/css/output.css ./static/css/output.css
RUN ENVIRONMENT=development DEBUG=false USE_CLOUDINARY=false DATABASE_URL=sqlite:///:memory: python manage.py collectstatic --noinput
RUN useradd --create-home --uid 10001 amisangrah && mkdir -p /app/private_media /app/media && chown -R amisangrah:amisangrah /app/private_media /app/media
USER amisangrah
EXPOSE 8000
CMD ["sh", "scripts/start.sh"]
