FROM node:22-alpine AS constructor
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

# Al ejecutarse como servicio init, copia dist/ al volumen compartido /out.
CMD ["sh", "-c", "rm -rf /out/* && cp -r /app/dist/. /out/"]
