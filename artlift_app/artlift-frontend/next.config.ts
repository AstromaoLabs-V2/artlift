import type { NextConfig } from "next";

// const supabaseHost = process.env.SUPABASE_URL?.replace(/^https?:\/\//, '');

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Lets the Google sign-in popup talk back to the page.
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Cross-Origin-Opener-Policy", value: "same-origin-allow-popups" },
        ],
      },
    ];
  },
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "xzsyaboxuwomztxntiep.supabase.co",
        pathname: "/storage/v1/object/public/**", 
      },
    ],
  },
};

export default nextConfig;
