import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/components/providers";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "RAG-KMS — RAG Knowledge Management System",
  description:
    "Platform pengelolaan dokumen, OCR, chunking, embedding, dan Vector Database (Qdrant) untuk aplikasi RAG & LLM eksternal.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id">
      <body>
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
