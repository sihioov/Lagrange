import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { InvitedEtfWorkspace } from "@/components/invited-etf/invited-etf-workspace";
import { RoutePage } from "@/components/pages/route-page";
import { getServerSession } from "@/lib/api/server-session";
import { invitedEtfDictionary } from "@/lib/i18n/dictionaries/invited-etf";
import { getLocale } from "@/lib/i18n/server";
import { isInvitedEtfSyntheticMode } from "@/lib/products/invited-etf-mode";

export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";
export const revalidate = 0;

export const metadata: Metadata = {
  title: "Invited ETF research",
};

export default async function InvitedEtfPage() {
  const [locale, session] = await Promise.all([getLocale(), getServerSession()]);
  if (!isInvitedEtfSyntheticMode() || session.role !== "member") notFound();
  const copy = invitedEtfDictionary[locale];
  return (
    <RoutePage description={copy.pageDescription} title={copy.pageTitle}>
      <InvitedEtfWorkspace locale={locale} />
    </RoutePage>
  );
}
