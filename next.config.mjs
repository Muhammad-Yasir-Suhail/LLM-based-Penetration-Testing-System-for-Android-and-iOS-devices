/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  swcMinify: true,
  // Dev only: keep compiled pages in memory. The defaults (unload after 60 s, keep 5 pages) made
  // `next dev` recompile a feature page each time you returned to it, which felt like slow navigation.
  onDemandEntries: {
    maxInactiveAge: 60 * 60 * 1000,
    pagesBufferLength: 40,
  },
};

export default nextConfig;
