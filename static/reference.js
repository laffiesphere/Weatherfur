/* The API reference on /docs: Swagger UI (static/vendor/swagger-ui, pinned
   5.34.1, served from here so no visit loads a third-party script) drawing
   /openapi.json inside the site's own page.

   The page header already says what the API is, so Swagger's info block is
   hidden (reference.css), and the schema list at the bottom is left out: each
   response shows its own shape where it is needed.

   ES2018 on purpose: see tests/test_frontend_syntax.py. */

(function () {
  const host = document.getElementById('swagger-ui');
  if (!host || typeof SwaggerUIBundle !== 'function') {
    if (host) host.textContent = 'The reference could not load. The raw spec is at /openapi.json.';
    return;
  }
  SwaggerUIBundle({
    url: '/openapi.json',
    dom_id: '#swagger-ui',
    layout: 'BaseLayout',
    deepLinking: true,
    docExpansion: 'list',
    defaultModelsExpandDepth: -1,
    defaultModelExpandDepth: 2,
    displayRequestDuration: true,
    tryItOutEnabled: false,
    syntaxHighlight: { activated: true, theme: 'obsidian' },
  });
})();
