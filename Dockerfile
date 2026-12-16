# The Helious MCP server as a container: the Node stdio bridge, which forwards
# every call to the hosted server at https://api.helious.io/mcp. Used by
# directory checks (Glama) that start a server and send it introspection
# requests, and by anyone who wants the bridge in a container.
#
#   docker build -t helious-mcp .
#   docker run -i --rm -e HELIOUS_API_KEY=hel_... helious-mcp
#
# The container needs outbound HTTPS to api.helious.io; there is no data in it.
FROM node:22-alpine
WORKDIR /app
COPY node/package.json node/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY node/bin ./bin
ENV NODE_ENV=production
ENTRYPOINT ["node", "bin/helious-mcp.js"]
