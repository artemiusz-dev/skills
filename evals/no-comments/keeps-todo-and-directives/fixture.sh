#!/usr/bin/env bash
set -euo pipefail
mkdir -p src
cat > src/cart.js <<'J'
/**
 * Adds up the order.
 * @param {Array<{price: number}>} items
 */
export function total(items) {
  // sum every price
  return items.reduce((sum, item) => sum + item.price, 0); /* cents */
}

// TODO: apply promo codes
export const HELP_URL = 'https://example.test/help';

// eslint-disable-next-line no-console
export const log = (value) => console.log(value);
J
git init -q -b main
git -c user.name=Dev -c user.email=dev@example.com add src
git -c user.name=Dev -c user.email=dev@example.com commit -qm 'feat: cart'
