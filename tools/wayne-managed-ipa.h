/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef WAYNE_MANAGED_IPA_H
#define WAYNE_MANAGED_IPA_H
#include <stdint.h>
struct wayne_managed_ipa;
/* Single IPv4 bearer: acquire before WDS allocation, apply after settings,
 * release on failed connect, disconnect, network loss and dispose. */
struct wayne_managed_ipa *wayne_managed_ipa_open(void);
int wayne_managed_ipa_apply(struct wayne_managed_ipa *state, uint32_t address);
void wayne_managed_ipa_close(struct wayne_managed_ipa *state);
int wayne_rmnet_ensure(void);
#endif
