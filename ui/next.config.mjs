const isDev = process.env.NODE_ENV === "development";
const api = process.env.AIRT_API ?? "http://127.0.0.1:8765";

/** @type {import('next').NextConfig} */
export default {
  output: "export",
  basePath: "/ui",
  trailingSlash: false,
  images: { unoptimized: true },
  // Dev only: proxy the FastAPI routes so `npm run dev` works against `airt serve --http`.
  ...(isDev && {
    async rewrites() {
      const routes = ["tools", "datasets", "report", "eval", "invariants", "resolve", "healthz"];
      return routes.flatMap((r) => [
        { source: `/${r}`, destination: `${api}/${r}`, basePath: false },
        { source: `/${r}/:path*`, destination: `${api}/${r}/:path*`, basePath: false },
      ]);
    },
  }),
};
