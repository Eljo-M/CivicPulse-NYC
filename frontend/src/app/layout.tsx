import React from "react";
import "./globals.css";

export const metadata = {
  title: "CivicPulse-NYC | Staten Island & NYC Nonprofit Bottleneck Tracker",
  description:
    "311, HPD Housing Violations, and MTA Bus Corridor bottleneck tracker with RBAC and automated PII redaction.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a href="#main-dashboard" className="skip-link">
          Skip to main dashboard
        </a>
        {children}
      </body>
    </html>
  );
}
