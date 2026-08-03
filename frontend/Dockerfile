FROM node:20-alpine

WORKDIR /app

# Copy the lockfile too so the dev image matches CI and production builds.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 3000
CMD ["npm", "run", "dev"]
