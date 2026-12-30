import type { ReactNode } from "react";
import "./globals.css";
import { AuthProvider } from "@/lib/auth";

export const metadata = {
  title: "MedLattice™ — Healthcare Data Quality, Analytics & FHIR Interoperability",
  description:
    "Reproducible healthcare data quality, clinical analytics and bounded FHIR R4 interoperability demonstration using synthetic records.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
