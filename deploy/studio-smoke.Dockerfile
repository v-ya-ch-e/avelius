# Verification-only image carried in the private release bundle.
FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530
WORKDIR /smoke
ENV CI=true PLAYWRIGHT_BROWSERS_PATH=/opt/chromium
COPY package.json package-lock.json .npmrc ./
RUN npm ci && npx playwright install --with-deps chromium --only-shell && rm -rf /var/lib/apt/lists/* /root/.npm
COPY . .
CMD ["./node_modules/.bin/playwright", "test", "--config=playwright.service.config.ts"]
