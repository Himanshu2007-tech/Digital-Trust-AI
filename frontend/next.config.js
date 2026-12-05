/** @type {import('next').NextConfig} */
const rawApiUrl =
  process.env.BACKEND_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  'http://127.0.0.1:8000';
const backendOrigin = rawApiUrl.replace(/\/api\/?$/, '').replace(/\/+$/, '');

const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: `${backendOrigin}/api/:path*`, // Proxy to FastAPI backend
      },
    ];
  },
};

module.exports = nextConfig;
