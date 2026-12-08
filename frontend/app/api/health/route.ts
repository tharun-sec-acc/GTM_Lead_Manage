import { NextResponse } from "next/server";

export async function GET() {
  return NextResponse.json({
    status: "ok",
    healthy: true,
    service: "gtmprospecting-frontend",
    environment: process.env.NODE_ENV || "development",
    timestamp: new Date().toISOString(),
  });
}
