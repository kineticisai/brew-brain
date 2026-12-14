const backend = process.env.BREW_BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig = {
  experimental: {
    // The default of 30 s ends a request while the model is still composing or
    // loading. The backend itself gives up after 300 s (backend/brewbrain/adapters.py).
    proxyTimeout: 330_000,
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

export default nextConfig;
