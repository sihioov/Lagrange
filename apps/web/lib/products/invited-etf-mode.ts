import "server-only";

/** Only the isolated invited deployment opts into this product landing. */
export function isInvitedEtfSyntheticMode(): boolean {
  return process.env["INVITED_ETF_MODE"] === "synthetic";
}
