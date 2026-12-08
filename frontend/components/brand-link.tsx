import Image from "next/image";
import Link from "next/link";

export default function BrandLink({
  href = "/",
  onClick,
}: {
  href?: "/" | "/dashboard";
  onClick?: () => void;
}) {
  return (
    <Link
      href={href}
      onClick={onClick}
      className="ip-brand"
      aria-label={href === "/" ? "InsightPilots home" : "InsightPilots dashboard"}
    >
      <Image src="/icon.svg" width={40} height={40} alt="" unoptimized />
      <span>InsightPilots</span>
    </Link>
  );
}
