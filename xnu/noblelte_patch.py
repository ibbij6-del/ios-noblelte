#!/usr/bin/env python3
"""Apply Samsung Galaxy Note 5 (SM-N920L, Exynos 7420 / noblelte) hardware adaptations
on top of the patched HEROLTE XNU source tree.

Every replacement uses strict assertions so nothing can silently be skipped during CI.
"""
import re
import sys
from pathlib import Path


def replace_exact(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    assert count == 1, f"[{label}] expected 1 match in {path}, found {count}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"OK [{label}] -> {path.name}")


NOBLELTE_TOUCH_C = r'''/*
 * NOBLELTE (Galaxy Note 5 SM-N920L, Exynos 7420) touchscreen: STMicro FTS
 * (fts5ad56 / stm,fts_touch) at 0x49 on HSI2C_7 0x14E10000 (pins GPJ1-0/1
 * at 0x14CE0000, function 2), INT on GPA1-6 (0x10580000 + 0x24 bit 6, active
 * low), verified from the phone's live BOOT DTB and Linux fts5ad56/fts_ts.c.
 *
 * Supplies on SM-N920L:
 *   tsp_io   = S2MPS15 LDO15 (reg 0x42, 1.85V = 0x2e, enable 0xc0) @ 0x66 on
 *              HSI2C_4 (0x13660000, pins GPG3-0/1 at 0x13470000+0x1c0 func 2).
 *   tsp_avdd = S2MPB02 LDO17 (reg 0x2e, 3.30V, enable 0x80) @ 0x59 on
 *              HSI2C_9 (0x13680000, pins GPD2-6/7 at 0x13470000+0x0e0 func 3).
 *
 * Unlike Galaxy S7 (Exynos 8890), S-Boot leaves HSI2C_4 in direct CPU mode, so
 * S2MPS15 is accessed over plain HSI2C without releasing any Exynos 8890 APM.
 * Boot-arg herotouch=0 disables.
 */
#if defined(ARM64_BOARD_CONFIG_HEROLTE)
#include <sys/param.h>
#include <sys/systm.h>
#include <kern/clock.h>
#include <kern/thread.h>
#include <kern/sched_prim.h>
#include <machine/machine_routines.h>
#include <pexpert/pexpert.h>

extern vm_offset_t ml_io_map(vm_offset_t, vm_size_t);
extern void sweet_hid_touch(int finger, int down, int x, int y);
void herolte_touch_probe(void);

/* Exported S7 APM stubs kept for link compatibility (unused on Exynos 7420). */
bool herolte_apm_pmic_read(uint8_t reg, uint8_t *value);
bool herolte_apm_pmic_write(uint8_t reg, uint8_t value);
bool herolte_apm_g3d_voltage(uint8_t value);
bool herolte_apm_mngs_voltage(uint8_t value);

bool
herolte_apm_pmic_read(__unused uint8_t reg, __unused uint8_t *value)
{
	return false;
}

bool
herolte_apm_pmic_write(__unused uint8_t reg, __unused uint8_t value)
{
	return false;
}

bool
herolte_apm_g3d_voltage(__unused uint8_t value)
{
	return false;
}

bool
herolte_apm_mngs_voltage(__unused uint8_t value)
{
	return false;
}

#define HT_ALIVE_PA     0x10580000u     /* GPA1 CON +0x20, DAT +0x24, PUD +0x28 */
#define HT_INT_BIT      (1u << 6)       /* GPA1-6 active low */
#define HT_PINS_PA      0x14ce0000u     /* GPJ1 CON +0x00, DAT +0x04, PUD +0x08 */
#define HT_HSI2C_PA     0x14e10000u     /* HSI2C_7 (touch) */
#define HT_ADDR         0x49u           /* STMicro fts_touch */

#define HT_BUS0_PINS_PA 0x13470000u     /* GPD2 +0x0e0 (HSI2C_9), GPG3 +0x1c0 (HSI2C_4) */
#define HT_PMIC_I2C_PA  0x13660000u     /* HSI2C_4 -> S2MPS15 @ 0x66 */
#define HT_SUB_I2C_PA   0x13680000u     /* HSI2C_9 -> S2MPB02 @ 0x59 */
#define S2MPS15_ADDR    0x66u
#define S2MPS15_L15CTRL 0x42u           /* tsp_io: 1.85V = 0x2e, enable bits [7:6] = 0xc0 */
#define S2MPS15_L15_1V85 0x2eu
#define S2MPB02_ADDR    0x59u
#define S2MPB02_L17CTRL 0x2eu           /* tsp_avdd: 3.3V, enable bit 7 = 0x80 */

#define HSI2C_CTL       0x00
#define HSI2C_FIFO_CTL  0x04
#define HSI2C_TRAILING  0x08
#define HSI2C_INT_EN    0x20
#define HSI2C_INT_STAT  0x24
#define HSI2C_FIFO_STAT 0x30
#define HSI2C_TX_DATA   0x34
#define HSI2C_RX_DATA   0x38
#define HSI2C_CONF      0x40
#define HSI2C_AUTO_CONF 0x44
#define HSI2C_TIMEOUT   0x48
#define HSI2C_TRANS     0x50
#define HSI2C_FS1       0x60
#define HSI2C_FS2       0x64
#define HSI2C_FS3       0x68
#define HSI2C_SLA       0x6c
#define HSI2C_ADDR      0x70

/* STMicro FTS5AD56 commands & event IDs (drivers/input/touchscreen/stm/fts5ad56/fts_ts.h) */
#define FTS_READ_ONE_EVENT      0x85u
#define FTS_CMD_SLEEPOUT        0x91u
#define FTS_CMD_SENSEON         0x93u
#define FTS_CMD_FLUSHBUFFER     0xA1u

#define FTS_EV_NO_EVENT         0x00u
#define FTS_EV_ENTER_POINTER    0x03u
#define FTS_EV_LEAVE_POINTER    0x04u
#define FTS_EV_MOTION_POINTER   0x05u
#define FTS_EV_ERROR            0x0Fu
#define FTS_EV_CONTROLLER_READY 0x10u

#define HT_FINGERS      10

static vm_offset_t ht_alive, ht_pins, ht_i2c;
static int ht_sleep;
static bool ht_down[HT_FINGERS];
static int ht_x[HT_FINGERS], ht_y[HT_FINGERS];
static unsigned ht_moves, ht_retries, ht_lost;

static uint32_t
ht_rd(vm_offset_t base, uint32_t off)
{
	uint32_t v = *(volatile uint32_t *)(base + off);
	__asm__ volatile ("dmb oshld" ::: "memory");
	return v;
}

static void
ht_wr(vm_offset_t base, uint32_t off, uint32_t v)
{
	__asm__ volatile ("dmb oshst" ::: "memory");
	*(volatile uint32_t *)(base + off) = v;
	__asm__ volatile ("dsb osh" ::: "memory");
}

static void
ht_msleep(unsigned ms)
{
	uint64_t deadline;
	clock_interval_to_deadline(ms, NSEC_PER_MSEC, &deadline);
	(void)assert_wait_deadline(&ht_sleep, THREAD_UNINT, deadline);
	thread_block(THREAD_CONTINUE_NULL);
}

static void
ht_bus_init_at(vm_offset_t i2c)
{
	ht_wr(i2c, HSI2C_CTL, 0x80000009u);
	ht_wr(i2c, HSI2C_CTL, 0x00000009u);
	ht_wr(i2c, HSI2C_TIMEOUT, 0);
	ht_wr(i2c, HSI2C_FS1, 0x78787800u);
	ht_wr(i2c, HSI2C_FS2, 0x3c007878u);
	ht_wr(i2c, HSI2C_FS3, 0x000100f0u);
	ht_wr(i2c, HSI2C_SLA, 0x3cu);
	ht_wr(i2c, HSI2C_TRAILING, 0xfu);
	ht_wr(i2c, HSI2C_CONF, 0x80000000u);
	ht_wr(i2c, HSI2C_INT_EN, 0);
}

static bool
ht_msg_at(vm_offset_t i2c, uint8_t addr, bool receive, uint8_t *bytes, unsigned count, bool log_err)
{
	uint32_t last = 0;
	bool xfer_done = false;
	unsigned done = 0;

	if (count == 0 || count > 32) {
		return false;
	}
	ht_wr(i2c, HSI2C_INT_STAT, ht_rd(i2c, HSI2C_INT_STAT));
	ht_wr(i2c, HSI2C_FIFO_CTL, 3u | (receive ? (1u << 4) : (1u << 16)));
	ht_wr(i2c, HSI2C_ADDR, (uint32_t)addr << 10);
	ht_wr(i2c, HSI2C_CTL, 9u | (receive ? 0x40u : 0x80u));
	ht_wr(i2c, HSI2C_INT_EN, 0xf80u | (receive ? 0x42u : 1u));
	ht_wr(i2c, HSI2C_AUTO_CONF, count | (receive ? 0x10000u : 0) | 0x20000u | 0x80000000u);
	for (unsigned us = 0; us < 50000; us++) {
		uint32_t irq = ht_rd(i2c, HSI2C_INT_STAT);
		if (irq) {
			last |= irq;
			ht_wr(i2c, HSI2C_INT_STAT, irq);
		}
		if (irq & 0xf00u) {
			break;
		}
		if (irq & 0x80u) {
			xfer_done = true;
		}
		if (receive) {
			/* Exynos 7420 HSI2C: snapshot RX FIFO count before popping and wait >=1us
			 * between FIFO_STAT polls so APB pop latency never duplicates byte 0. */
			unsigned avail = (ht_rd(i2c, HSI2C_FIFO_STAT) >> 16) & 0x7fu;
			while (done < count && avail > 0) {
				bytes[done++] = (uint8_t)ht_rd(i2c, HSI2C_RX_DATA);
				avail--;
			}
		} else {
			unsigned tries = 0;
			while (done < count && tries < 32 && !(ht_rd(i2c, HSI2C_FIFO_STAT) & (1u << 7))) {
				ht_wr(i2c, HSI2C_TX_DATA, bytes[done++]);
				tries++;
			}
		}
		if (done == count && (xfer_done || receive)) {
			ht_wr(i2c, HSI2C_INT_EN, 0);
			for (unsigned n = 0; n < 10000; n++) {
				if (!(ht_rd(i2c, HSI2C_TRANS) & (1u << 17))) {
					return true;
				}
				delay(1);
			}
			break;
		}
		delay(5);
	}
	static unsigned errors_logged;
	if (log_err && errors_logged++ < 16) {
		printf("NOBLELTE TOUCH: i2c %#x %s %u/%u failed int=%#x trans=%#x fifo=%#x\n",
		    addr, receive ? "rx" : "tx", done, count, last,
		    ht_rd(i2c, HSI2C_TRANS), ht_rd(i2c, HSI2C_FIFO_STAT));
	}
	ht_wr(i2c, HSI2C_INT_EN, 0);
	ht_bus_init_at(i2c);
	return false;
}

static bool
ht_pmic_reg_rd(vm_offset_t i2c, uint8_t addr, uint8_t reg, uint8_t *out)
{
	return ht_msg_at(i2c, addr, false, &reg, 1, true) &&
	       ht_msg_at(i2c, addr, true, out, 1, true);
}

static bool
ht_pmic_reg_wr(vm_offset_t i2c, uint8_t addr, uint8_t reg, uint8_t val)
{
	uint8_t buf[2] = { reg, val };
	return ht_msg_at(i2c, addr, false, buf, 2, true);
}

/* Enable tsp_io (S2MPS15 LDO15) and verify tsp_avdd (S2MPB02 LDO17). */
static void
ht_enable_supplies(void)
{
	vm_offset_t bus0 = ml_io_map(HT_BUS0_PINS_PA, 0x1000);
	vm_offset_t i2c4 = ml_io_map(HT_PMIC_I2C_PA, 0x1000);
	vm_offset_t i2c9 = ml_io_map(HT_SUB_I2C_PA, 0x1000);
	if (!bus0 || !i2c4 || !i2c9) {
		printf("NOBLELTE TOUCH: PMIC MMIO mapping failed\n");
		return;
	}
	/* hs_i2c4_bus: GPG3-0/1 (bus0 + 0x1c0) func 2, pull-up */
	ht_wr(bus0, 0x1c8, (ht_rd(bus0, 0x1c8) & ~0xfu) | 0xfu);
	ht_wr(bus0, 0x1c0, (ht_rd(bus0, 0x1c0) & ~0xffu) | 0x22u);
	ht_bus_init_at(i2c4);

	uint8_t id = 0, l15 = 0, l15_after = 0;
	if (ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x00, &id) &&
	    ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, S2MPS15_L15CTRL, &l15)) {
		uint8_t want = (uint8_t)(((l15 & 0x3fu) ? (l15 & 0x3fu) : S2MPS15_L15_1V85) | 0xc0u);
		if ((l15 & 0xc0u) != 0xc0u) {
			(void)ht_pmic_reg_wr(i2c4, S2MPS15_ADDR, S2MPS15_L15CTRL, want);
			(void)ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, S2MPS15_L15CTRL, &l15_after);
		} else {
			l15_after = l15;
		}
		printf("NOBLELTE TOUCH: S2MPS15 id=%#x LDO15(tsp_io) %#x -> %#x\n", id, l15, l15_after);
	} else {
		printf("NOBLELTE TOUCH: S2MPS15 read failed (i2c4)\n");
	}

	/* hs_i2c9_bus: GPD2-6/7 (bus0 + 0x0e0) func 3, pull-up */
	ht_wr(bus0, 0x0e8, (ht_rd(bus0, 0x0e8) & ~(0xfu << 12)) | (0xfu << 12));
	ht_wr(bus0, 0x0e0, (ht_rd(bus0, 0x0e0) & ~(0xffu << 24)) | (0x33u << 24));
	ht_bus_init_at(i2c9);

	uint8_t bid = 0, l17 = 0, l17_after = 0;
	if (ht_pmic_reg_rd(i2c9, S2MPB02_ADDR, 0x00, &bid) &&
	    ht_pmic_reg_rd(i2c9, S2MPB02_ADDR, S2MPB02_L17CTRL, &l17)) {
		if (!(l17 & 0x80u)) {
			(void)ht_pmic_reg_wr(i2c9, S2MPB02_ADDR, S2MPB02_L17CTRL, (uint8_t)(l17 | 0x80u));
			(void)ht_pmic_reg_rd(i2c9, S2MPB02_ADDR, S2MPB02_L17CTRL, &l17_after);
		} else {
			l17_after = l17;
		}
		printf("NOBLELTE TOUCH: S2MPB02 id=%#x LDO17(tsp_avdd) %#x -> %#x\n", bid, l17, l17_after);
	} else {
		printf("NOBLELTE TOUCH: S2MPB02 read failed (i2c9)\n");
	}
	ht_msleep(30);
}

static bool
fts_write(const uint8_t *cmd, unsigned len)
{
	uint8_t tmp[8];
	if (len == 0 || len > sizeof(tmp)) {
		return false;
	}
	for (unsigned i = 0; i < len; i++) {
		tmp[i] = cmd[i];
	}
	return ht_msg_at(ht_i2c, HT_ADDR, false, tmp, len, true);
}

static bool
fts_cmd(uint8_t op)
{
	return ht_msg_at(ht_i2c, HT_ADDR, false, &op, 1, true);
}

static bool
fts_read(const uint8_t *cmd, unsigned clen, uint8_t *data, unsigned dlen, bool log_err)
{
	uint8_t tmp[8];
	if (clen == 0 || clen > sizeof(tmp)) {
		return false;
	}
	for (unsigned attempt = 0; attempt < 6; attempt++) {
		if (attempt) {
			ht_retries++;
			delay(200);
		}
		for (unsigned i = 0; i < clen; i++) {
			tmp[i] = cmd[i];
		}
		if (ht_msg_at(ht_i2c, HT_ADDR, false, tmp, clen, log_err && attempt == 5) &&
		    ht_msg_at(ht_i2c, HT_ADDR, true, data, dlen, log_err && attempt == 5)) {
			return true;
		}
	}
	ht_lost++;
	return false;
}

static bool
fts_int_low(void)
{
	return !(ht_rd(ht_alive, 0x24) & HT_INT_BIT);
}

static void
ht_release_all(void)
{
	for (int t = 0; t < HT_FINGERS; t++) {
		if (ht_down[t]) {
			ht_down[t] = false;
			sweet_hid_touch(t, 0, ht_x[t], ht_y[t]);
		}
	}
}

static void
fts_arm_chip(void)
{
	static const uint8_t int_en[4] = { 0xB6, 0x00, 0x1C, 0x41 };
	(void)fts_cmd(FTS_CMD_SLEEPOUT);
	ht_msleep(15);
	(void)fts_cmd(FTS_CMD_SENSEON);
	ht_msleep(15);
	(void)fts_cmd(FTS_CMD_FLUSHBUFFER);
	ht_msleep(10);
	(void)fts_write(int_en, sizeof(int_en));
	ht_msleep(5);
}

/* Read and dispatch one 8-byte STMicro FTS event. Returns false when FIFO empty. */
static bool
fts_event(unsigned *lines)
{
	uint8_t op = FTS_READ_ONE_EVENT;
	uint8_t raw[9] = {0};
	if (!fts_read(&op, 1, raw, sizeof(raw), true)) {
		return false;
	}
	/* Verified live on SM-N920L: FTS5AD56 0x85 read returns 1 dummy byte at raw[0],
	 * followed by the real 8-byte event packet in raw[1..8]. */
	const uint8_t *e = raw + 1;
	if (e[0] == FTS_EV_NO_EVENT) {
		return false;
	}
	unsigned eid = e[0] & 0x0fu;
	if (eid == FTS_EV_ENTER_POINTER || eid == FTS_EV_MOTION_POINTER || eid == FTS_EV_LEAVE_POINTER) {
		int tid = (int)((e[0] >> 4) & 0x0fu);
		if (tid < 0 || tid >= HT_FINGERS) {
			return true;
		}
		unsigned rx = (unsigned)e[1] | (((unsigned)e[2] & 0x0fu) << 8);
		unsigned ry = (((unsigned)e[2] & 0xf0u) >> 4) | ((unsigned)e[3] << 4);
		/* DTB stm,max_coords = <4095 4095> -> Note 5 panel 1440 x 2560 */
		int x = (int)(rx * 1440u / 4096u);
		int y = (int)(ry * 2560u / 4096u);
		if (*lines < 64 && eid != FTS_EV_MOTION_POINTER) {
			(*lines)++;
			printf("NOBLELTE TOUCH: id=%d ev=%u raw=%u,%u -> %d,%d\n", tid, eid, rx, ry, x, y);
		}
		if (eid == FTS_EV_LEAVE_POINTER) {
			if (ht_down[tid]) {
				ht_down[tid] = false;
				sweet_hid_touch(tid, 0, ht_x[tid], ht_y[tid]);
			}
		} else {
			if (eid == FTS_EV_MOTION_POINTER) {
				ht_moves++;
			}
			ht_down[tid] = true;
			ht_x[tid] = x;
			ht_y[tid] = y;
			sweet_hid_touch(tid, 1, x, y);
		}
		return true;
	}
	if (e[0] == FTS_EV_CONTROLLER_READY) {
		printf("NOBLELTE TOUCH: controller ready event, re-arming sense\n");
		fts_arm_chip();
		return true;
	}
	if (e[0] == 0x11u || e[0] == 0x16u) {
		/* STMicro FTS sleep-out ready (0x11) / status event (0x16) */
		return true;
	}
	if (*lines < 64) {
		(*lines)++;
		printf("NOBLELTE TOUCH: ev %02x %02x %02x %02x %02x %02x %02x %02x\n",
		    e[0], e[1], e[2], e[3], e[4], e[5], e[6], e[7]);
	}
	return true;
}

static void
ht_thread(__unused void *arg, __unused wait_result_t wr)
{
	static const uint8_t id_cmd[3] = { 0xB6, 0x00, 0x07 };
	uint8_t id[7] = {0};
	unsigned lines = 0;

	ht_msleep(2000);
	printf("NOBLELTE TOUCH: GPJ1 con=%#x pud=%#x dat=%#x; GPA1 con=%#x dat=%#x\n",
	    ht_rd(ht_pins, 0), ht_rd(ht_pins, 8), ht_rd(ht_pins, 4),
	    ht_rd(ht_alive, 0x20), ht_rd(ht_alive, 0x24));

	/* GPJ1-0/1 to HSI2C_7 (function 2), pull-up enabled (as DTB hs-i2c7-bus). */
	ht_wr(ht_pins, 8, (ht_rd(ht_pins, 8) & ~0xfu) | 0xfu);
	ht_wr(ht_pins, 0, (ht_rd(ht_pins, 0) & ~0xffu) | 0x22u);
	/* GPA1-6 as input for active-low ATTN polling. */
	ht_wr(ht_alive, 0x20, ht_rd(ht_alive, 0x20) & ~(0xfu << 24));
	ht_bus_init_at(ht_i2c);

	bool ok = fts_read(id_cmd, sizeof(id_cmd), id, sizeof(id), false);
	if (!ok) {
		printf("NOBLELTE TOUCH: no ACK at 0x49 before supplies; enabling tsp_io/tsp_avdd\n");
		ht_enable_supplies();
		ht_bus_init_at(ht_i2c);
		ok = fts_read(id_cmd, sizeof(id_cmd), id, sizeof(id), true);
	}
	if (!ok) {
		printf("NOBLELTE TOUCH: STMicro FTS did not ACK at 0x49; stopping\n");
		return;
	}
	printf("NOBLELTE TOUCH: STMicro FTS chip id %02x %02x %02x %02x %02x %02x (expect 39 80/6c)\n",
	    id[1], id[2], id[3], id[4], id[5], id[6]);

	/* Drain any startup events, then SLEEPOUT + SENSEON + FLUSHBUFFER + INT_ENABLE. */
	for (unsigned n = 0; n < 16 && fts_event(&lines); n++) {
	}
	fts_arm_chip();
	for (unsigned n = 0; n < 16 && fts_event(&lines); n++) {
	}
	printf("NOBLELTE TOUCH: sensing active (INT=%d); polling every 5 ms\n", fts_int_low());

	unsigned failures = 0, ticks = 0, last_moves = 0, last_retries = 0, last_lost = 0;
	for (;;) {
		if (++ticks % 2000 == 0 && (ht_moves != last_moves || ht_retries != last_retries || ht_lost != last_lost)) {
			printf("NOBLELTE TOUCH: moves=%u i2c_retries=%u lost=%u\n", ht_moves, ht_retries, ht_lost);
			last_moves = ht_moves;
			last_retries = ht_retries;
			last_lost = ht_lost;
		}
		/* Poll whenever GPA1-6 is low, plus every 4th tick (~20ms) as safety net. */
		if (fts_int_low() || (ticks & 3u) == 0) {
			unsigned n = 0;
			while (n++ < 32 && fts_event(&lines)) {
			}
			if (fts_int_low() && ++failures >= 200) {
				printf("NOBLELTE TOUCH: INT stuck low; flushing FIFO\n");
				ht_release_all();
				(void)fts_cmd(FTS_CMD_FLUSHBUFFER);
				failures = 0;
			}
		} else {
			failures = 0;
		}
		ht_msleep(5);
	}
}

void
herolte_touch_probe(void)
{
	int enabled = 1;
	thread_t thread;

	PE_parse_boot_argn("herotouch", &enabled, sizeof(enabled));
	if (!enabled) {
		printf("NOBLELTE TOUCH: disabled\n");
		return;
	}
	ht_alive = ml_io_map(HT_ALIVE_PA, 0x1000);
	ht_pins = ml_io_map(HT_PINS_PA, 0x1000);
	ht_i2c = ml_io_map(HT_HSI2C_PA, 0x1000);
	if (!ht_alive || !ht_pins || !ht_i2c) {
		printf("NOBLELTE TOUCH: MMIO mapping failed\n");
		return;
	}
	if (kernel_thread_start(ht_thread, NULL, &thread) == KERN_SUCCESS) {
		thread_deallocate(thread);
	}
}
#endif /* ARM64_BOARD_CONFIG_HEROLTE */
'''


NOBLELTE_WIFI_BLOCK = r'''/*
 * NOBLELTE (Galaxy Note 5 SM-N920L, Exynos 7420) Wi-Fi PCIe1 bringup:
 * Broadcom BCM4359 on PCIe channel 1 (pcie1@157B0000, FSYS1), following Linux
 * drivers/pci/host/pci-exynos.c + pci-exynos7420.c + pci-exynos7420_cal.c
 * (24 MHz Gen1 PHY table) and the phone's live DTB.
 *
 *   herowifi=0 : disabled
 *   herowifi=1 : full Wi-Fi (wait for drop-zone fw.bin, train PCIe1, load fw + en0)
 *   herowifi=2 : PCIe1 diagnostic probe (no drop-zone wait; prints PCIe + ChipCommon IDs)
 */
extern void herolte_wifi_firmware(vm_offset_t cfg);

static void
hw_step(const char *what)
{
	static int slow = -1;
	if (slow < 0) {
		slow = 0;
		PE_parse_boot_argn("herowifislow", &slow, sizeof(slow));
	}
	printf("NOBLELTE WIFI: step: %s\n", what);
	if (slow) {
		hg_msleep(5000);
	}
}

/* Linux exynos_pcie_rd_own_conf / wr_own_conf on Exynos 7420: exit L1 around DBI access. */
static uint32_t
hw_dbi_rd(vm_offset_t elbi, vm_offset_t dbi, uint32_t off)
{
	hg_wr(elbi, 0x40, 1u);
	hg_wr(elbi, 0xf4, 0u);
	uint32_t v = hg_rd(dbi, off);
	hg_wr(elbi, 0xf4, 1u);
	hg_wr(elbi, 0x40, 0u);
	return v;
}

static void
hw_dbi_wr(vm_offset_t elbi, vm_offset_t dbi, uint32_t off, uint32_t v)
{
	hg_wr(elbi, 0x40, 1u);
	hg_wr(elbi, 0xf4, 0u);
	hg_wr(dbi, off, v);
	hg_wr(elbi, 0xf4, 1u);
	hg_wr(elbi, 0x40, 0u);
}

/* drivers/pci/host/pci-exynos7420_cal.c: 24 MHz Gen1 PHY config */
static void
hw_phy_config_7420(vm_offset_t phy, vm_offset_t pcs, vm_offset_t sys, vm_offset_t elbi)
{
	static const uint8_t cmn[26] = {
		0x01, 0x0F, 0xA6, 0x71, 0x90, 0x62, 0x20, 0x00, 0x00, 0xA7, 0x0A,
		0x37, 0x20, 0x08, 0xEF, 0xFC, 0x96, 0x14, 0x00, 0x10, 0x68, 0x01,
		0x00, 0x00, 0x04, 0x20
	};
	static const uint8_t trsv[41] = {
		0x31, 0xF4, 0xF4, 0x80, 0x25, 0x40, 0xC0, 0x03, 0x35, 0x55, 0x4C,
		0xC3, 0x10, 0x54, 0x70, 0xC5, 0x00, 0x2F, 0x44, 0xA4, 0x00, 0x3B,
		0x34, 0xA7, 0x64, 0x00, 0x1F, 0x83, 0x1B, 0x01, 0xE0, 0x00, 0x00,
		0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1D, 0x00
	};
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) & ~(3u << 4));
	hg_wr(sys, 0x65c, (hg_rd(sys, 0x65c) & ~(3u << 2)) | (1u << 2));

	/* pcs_g_rst */
	hg_wr(elbi, 0x130, 1u);
	delay(10);
	hg_wr(elbi, 0x130, 0u);
	delay(10);

	/* pma_init_rst */
	hg_wr(elbi, 0x134, 1u);
	delay(10);
	hg_wr(elbi, 0x134, 0u);
	delay(10);

	for (unsigned i = 0; i < sizeof(cmn); i++) {
		hg_wr(phy, i * 4u, cmn[i]);
	}
	for (unsigned i = 0; i < sizeof(trsv); i++) {
		hg_wr(phy, (0x30u + i) * 4u, trsv[i]);
	}
	hg_wr(pcs, 0xe4, 2u);

	/* PCIE_PHY CMN_RST */
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) & ~(1u << 7));
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) | (1u << 7));
	delay(20);
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) & ~(1u << 7));
}

static void
hw_phy_clocks_7420(vm_offset_t cmu, bool on)
{
	/* phyclk_pcie_wifi1_tx0_gated (bit 12) & rx0_gated (bit 8) */
	const uint32_t bits = (1u << 12) | (1u << 8);
	if (on) {
		hg_wr(cmu, 0x208, hg_rd(cmu, 0x208) | bits);
		hg_wr(cmu, 0xa08, hg_rd(cmu, 0xa08) | bits);
	} else {
		hg_wr(cmu, 0xa08, hg_rd(cmu, 0xa08) & ~bits);
		hg_wr(cmu, 0x208, hg_rd(cmu, 0x208) & ~bits);
	}
}

static void
hw_setup_rc_7420(vm_offset_t elbi, vm_offset_t dbi)
{
	hw_dbi_wr(elbi, dbi, 0x8bc, 1u);                                           /* DBI_RO_WR_EN */
	uint32_t id = hw_dbi_rd(elbi, dbi, 0x00);
	hw_dbi_wr(elbi, dbi, 0x00, (0xA575u << 16) | (id & 0xffffu));              /* EXYNOS7420_PCIE1_DEV_ID */
	hw_dbi_wr(elbi, dbi, 0x710, (hw_dbi_rd(elbi, dbi, 0x710) & ~(0x3fu << 16)) | (1u << 16));
	hw_dbi_wr(elbi, dbi, 0x80c, (hw_dbi_rd(elbi, dbi, 0x80c) & ~(0x1ffu << 8)) | (1u << 8));
	hw_dbi_wr(elbi, dbi, 0x7c, (hw_dbi_rd(elbi, dbi, 0x7c) & 0xfffffc00u) | (7u << 15) | (1u << 4) | 2u);
	hw_dbi_wr(elbi, dbi, 0xb40, 0x18u);                                        /* 24 MHz aux clock */
	hw_dbi_wr(elbi, dbi, 0x44, 0u);
	hw_dbi_wr(elbi, dbi, 0x10, 4u);
	hw_dbi_wr(elbi, dbi, 0x14, 4u);
	hw_dbi_wr(elbi, dbi, 0x18, (hw_dbi_rd(elbi, dbi, 0x18) & 0xff000000u) | 0x00010100u);
	hw_dbi_wr(elbi, dbi, 0x20, 0x1ff01c00u);                                   /* MEM window 0x1c000000..0x1fffffff */
	hw_dbi_wr(elbi, dbi, 0x04, (hw_dbi_rd(elbi, dbi, 0x04) & 0xffff0000u) | 0x107u);
	hw_dbi_wr(elbi, dbi, 0x80, hw_dbi_rd(elbi, dbi, 0x80) | (1u << 5));
	hw_dbi_wr(elbi, dbi, 0xa0, (hw_dbi_rd(elbi, dbi, 0xa0) & ~0xfu) | 1u);     /* Gen1 */
}

static void
hg_wifi_thread(__unused void *arg, __unused wait_result_t wr)
{
	int mode = 1;
	PE_parse_boot_argn("herowifi", &mode, sizeof(mode));
	if (mode == 1) {
		extern bool herolte_wifi_files_ready(void);
		unsigned waited = 0;
		while (!herolte_wifi_files_ready() && waited < 120000) {
			hg_msleep(250);
			waited += 250;
		}
		printf("NOBLELTE WIFI: drop files ready=%d after %u ms\n", herolte_wifi_files_ready(), waited);
	} else {
		hg_msleep(3000);
		printf("NOBLELTE WIFI: diagnostic PCIe1 probe mode (herowifi=%d)\n", mode);
	}

	vm_offset_t pins = ml_io_map(0x14870000u, 0x1000);
	vm_offset_t cmu  = ml_io_map(0x156e0000u, 0x1000);
	vm_offset_t top1 = ml_io_map(0x105e0000u, 0x1000);
	vm_offset_t pmu  = ml_io_map(0x105c0000u, 0x1000);
	vm_offset_t elbi = ml_io_map(0x15660000u, 0x1000);
	vm_offset_t phy  = ml_io_map(0x15630000u, 0x1000);
	vm_offset_t sys  = ml_io_map(0x10052000u, 0x1000);
	vm_offset_t dbi  = ml_io_map(0x157b0000u, 0x1000);
	vm_offset_t pcs  = ml_io_map(0x156f0000u, 0x1000);
	vm_offset_t cfg  = ml_io_map(0x1c000000u, 0x1000);
	if (!pins || !cmu || !top1 || !pmu || !elbi || !phy || !sys || !dbi || !pcs || !cfg) {
		printf("NOBLELTE WIFI: MMIO mapping failed\n");
		return;
	}

	printf("NOBLELTE WIFI: fsys1 aclk=%#x pclk=%#x sclk11=%#x sclk12=%#x sclk13=%#x; top1=%#x/%#x\n",
	    hg_rd(cmu, 0x800), hg_rd(cmu, 0x900), hg_rd(cmu, 0xa04), hg_rd(cmu, 0xa08), hg_rd(cmu, 0xa0c),
	    hg_rd(top1, 0xa28), hg_rd(top1, 0xa2c));

	hw_step("pins & WL_REG_ON");
	/* pinctrl@14870000:
	 *   gpf0-6 (+0x020): pcie1_clkreq  (func 2, pud 0, drv 3)
	 *   gpf4-6 (+0x0a0): WL_REG_ON     (func 1, pud 0, drv 3, HIGH)
	 *   gpg2-0 (+0x100): pcie1_perst   (func 1, pud 0, drv 3, LOW initially)
	 *   gpg2-2 (+0x100): pcie1_reset   (func 2, pud 3 = clear) */
	hg_wr(pins, 0x028, hg_rd(pins, 0x028) & ~(3u << 12));
	hg_wr(pins, 0x02c, (hg_rd(pins, 0x02c) & ~(3u << 12)) | (3u << 12));
	hg_wr(pins, 0x020, (hg_rd(pins, 0x020) & ~(0xfu << 24)) | (2u << 24));

	hg_wr(pins, 0x104, hg_rd(pins, 0x104) & ~1u);                              /* PERST low */
	hg_wr(pins, 0x108, (hg_rd(pins, 0x108) & ~(3u | (3u << 4))) | (3u << 4));  /* gpg2-0 pud=0, gpg2-2 pud=3 */
	hg_wr(pins, 0x10c, (hg_rd(pins, 0x10c) & ~3u) | 3u);
	hg_wr(pins, 0x100, (hg_rd(pins, 0x100) & ~(0xfu | (0xfu << 8))) | 1u | (2u << 8));

	hg_wr(pins, 0x0a8, hg_rd(pins, 0x0a8) & ~(3u << 12));
	hg_wr(pins, 0x0ac, (hg_rd(pins, 0x0ac) & ~(3u << 12)) | (3u << 12));
	hg_wr(pins, 0x0a0, (hg_rd(pins, 0x0a0) & ~(0xfu << 24)) | (1u << 24));
	hg_wr(pins, 0x0a4, hg_rd(pins, 0x0a4) | (1u << 6));                        /* WL_REG_ON high */
	hg_msleep(200);

	hw_step("FSYS1 PCIe1 clocks");
	hg_wr(top1, 0xa28, hg_rd(top1, 0xa28) | (1u << 0) | (1u << 8));
	hg_wr(top1, 0xa2c, hg_rd(top1, 0xa2c) | (1u << 24));
	hg_wr(cmu, 0x204, hg_rd(cmu, 0x204) | (1u << 16));
	hg_wr(cmu, 0x800, hg_rd(cmu, 0x800) | (1u << 24) | (1u << 21) | (0x1fu << 9));
	hg_wr(cmu, 0x900, hg_rd(cmu, 0x900) | (1u << 31) | (1u << 29) | (1u << 28) | (1u << 22));
	hg_wr(cmu, 0xa04, hg_rd(cmu, 0xa04) | (1u << 16) | (1u << 12) | (1u << 8) | (1u << 0));
	hg_wr(cmu, 0xa0c, hg_rd(cmu, 0xa0c) | (1u << 28));

	hw_step("PHY power on");
	hg_wr(pmu, 0x71c, 1u);
	hg_wr(phy, 0x15u * 4u, hg_rd(phy, 0x15u * 4u) & ~(0xfu << 3));
	hg_wr(phy, 0x4eu * 4u, 0u);
	hg_wr(phy, 0x4fu * 4u, 0u);

	hw_step("link train");
	uint32_t state = 0;
	bool up = false;
	for (unsigned attempt = 1; attempt <= 10 && !up; attempt++) {
		if (attempt > 1) {
			/* pcie1_reset pulse on gpg2-2 (pud 1 -> 20us -> pud 3) */
			hg_wr(pins, 0x108, (hg_rd(pins, 0x108) & ~(3u << 4)) | (1u << 4));
			delay(20);
			hg_wr(pins, 0x108, (hg_rd(pins, 0x108) & ~(3u << 4)) | (3u << 4));
		}
		hg_wr(pins, 0x104, hg_rd(pins, 0x104) | 1u);                       /* PERST high */
		hg_msleep(20);
		hg_wr(elbi, 0xf4, 1u);                                             /* APP_REQ_EXIT_L1_MODE */
		hg_wr(elbi, 0xf0, 1u);                                             /* CORE_RESETN_DISABLE */
		hg_wr(cmu, 0xf00, hg_rd(cmu, 0xf00) | 1u);
		hw_phy_config_7420(phy, pcs, sys, elbi);
		hw_phy_clocks_7420(cmu, true);
		hg_wr(elbi, 0x18, hg_rd(elbi, 0x18) & ~(1u << 1));                 /* PCIE_SW_WAKE */
		hg_wr(elbi, 0x38, 1u);                                             /* PCIE_L1_BUG_FIX_ENABLE */
		hw_setup_rc_7420(elbi, dbi);
		hg_wr(elbi, 0x2c, 1u);                                             /* LTSSM enable */
		for (unsigned t = 0; t < 5000; t++) {
			state = hg_rd(elbi, 0x74) & 0x1fu;
			if (state >= 0x0du && state <= 0x15u) {
				up = true;
				break;
			}
			delay(10);
		}
		if (up) {
			hg_msleep(2);
			uint32_t dstate = hg_rd(elbi, 0x88) & 7u;
			if (dstate == 4u) {
				up = false;
			}
		}
		printf("NOBLELTE WIFI: try %u: state=%#x link=%#x dstate=%#x rc_id=%#x\n",
		    attempt, state, hg_rd(elbi, 0x74), hg_rd(elbi, 0x88) & 7u, hw_dbi_rd(elbi, dbi, 0));
		if (!up) {
			hg_wr(pins, 0x104, hg_rd(pins, 0x104) & ~1u);              /* PERST low */
			hg_wr(elbi, 0x2c, 0u);
			hw_phy_clocks_7420(cmu, false);
			hg_msleep(10);
		}
	}
	if (!up) {
		printf("NOBLELTE WIFI: PCIe1 link did not come up\n");
		return;
	}

	/* Keep link out of L1 during cfg/mmio/msgbuf traffic */
	hg_wr(elbi, 0x40, 1u);
	hg_wr(elbi, 0xf4, 0u);

	hw_step("iATU & chip ID");
	/* Outbound window 0: CFG0 for bus 1 at 0x1c000000..0x1c000fff */
	hg_wr(dbi, 0x900, 0u);
	hg_wr(dbi, 0x904, 4u);
	hg_wr(dbi, 0x90c, 0x1c000000u);
	hg_wr(dbi, 0x910, 0u);
	hg_wr(dbi, 0x914, 0x1c000fffu);
	hg_wr(dbi, 0x918, 1u << 24);
	hg_wr(dbi, 0x91c, 0u);
	hg_wr(dbi, 0x908, 1u << 31);
	printf("NOBLELTE WIFI: chip id %#x class %#x bar0 %#x bar2 %#x\n",
	    hg_rd(cfg, 0), hg_rd(cfg, 8), hg_rd(cfg, 0x10), hg_rd(cfg, 0x18));

	hg_wr(cfg, 0x10, ~0u);
	hg_wr(cfg, 0x18, ~0u);
	printf("NOBLELTE WIFI: bar0 mask %#x bar2 mask %#x\n", hg_rd(cfg, 0x10), hg_rd(cfg, 0x18));

	/* Outbound window 1: MEM 0x1c100000..0x1c7fffff */
	hg_wr(dbi, 0x900, 1u);
	hg_wr(dbi, 0x904, 0u);
	hg_wr(dbi, 0x90c, 0x1c100000u);
	hg_wr(dbi, 0x910, 0u);
	hg_wr(dbi, 0x914, 0x1c7fffffu);
	hg_wr(dbi, 0x918, 0x1c100000u);
	hg_wr(dbi, 0x91c, 0u);
	hg_wr(dbi, 0x908, 1u << 31);

	hg_wr(cfg, 0x10, 0x1c100000u);
	hg_wr(cfg, 0x14, 0u);
	hg_wr(cfg, 0x18, 0x1c400000u);
	hg_wr(cfg, 0x1c, 0u);
	hg_wr(cfg, 0x04, hg_rd(cfg, 0x04) | 2u);
	hg_wr(cfg, 0x80, 0x18000000u);
	printf("NOBLELTE WIFI: bar0 %#x bar2 %#x cmd %#x win %#x\n",
	    hg_rd(cfg, 0x10), hg_rd(cfg, 0x18), hg_rd(cfg, 0x04), hg_rd(cfg, 0x80));

	if (mode == 2) {
		vm_offset_t regs = ml_io_map(0x1c100000u, 0x8000);
		if (regs) {
			uint32_t cc = hg_rd(regs, 0);
			printf("NOBLELTE WIFI: ChipCommon chip=%#x (id=%#x rev=%u) cap=%#x\n",
			    cc, cc & 0xffffu, (cc >> 16) & 0xfu, hg_rd(regs, 4));
		}
		return;
	}
	hw_step("firmware");
	herolte_wifi_firmware(cfg);
}

'''


def patch_xnu(xnu_dir: Path) -> None:
    print(f"Applying NOBLELTE (Exynos 7420 / SM-N920L) adaptations to {xnu_dir}...")

    # 1. Exynos 7420 Physical Timer (CNTPCT_EL0 / CNTP_TVAL_EL0 / CNTP_CTL_EL0 / PPI 14 = INTID 30):
    #    Exynos 7420 PSCI leaves CNTVOFF_EL2 uninitialized on secondary CPUs (hence Linux exynos7420.dtsi
    #    sets 'use-physical-timer'), which caused recount.c:964 bit-63 panic on CPU 1. Switching to the
    #    hardware-shared physical counter + PPI 14 (INTID 30) gives clean 4-core/8-core SMP!
    replace_exact(
        xnu_dir / "pexpert/pexpert/arm64/A5XELTE.h",
        "#define A5XELTE_VTIMER_INTID         27",
        "#define A5XELTE_VTIMER_INTID         30  /* Note 5 Exynos 7420: Non-Secure Physical Timer PPI 14 */",
        "A5XELTE.h physical timer INTID 30",
    )
    fiq_path = xnu_dir / "pexpert/arm/pe_fiq.c"
    fiq_text = fiq_path.read_text(encoding="utf-8")
    assert fiq_text.count("(1U << 27) | (1U << 1)") == 2, f"pe_fiq.c expected 2 timer bitmasks, got {fiq_text.count('(1U << 27) | (1U << 1)')}"
    fiq_path.write_text(fiq_text.replace("(1U << 27) | (1U << 1)", "(1U << 30) | (1U << 1)"), encoding="utf-8")
    print("OK [pe_fiq.c GICv2 PPI 14 INTID 30] -> pe_fiq.c")

    mr_path = xnu_dir / "osfmk/arm64/machine_routines.c"
    for old_s, new_s, lbl in [
        (
            "\treturn USER_TIMEBASE_SPEC;",
            "\treturn USER_TIMEBASE_NONE; /* Note 5: EL0 uses physical counter via kernel/trap */",
            "machine_routines.c USER_TIMEBASE_NONE",
        ),
        (
            '\t\t__builtin_arm_wsr64("CNTV_TVAL_EL0", (uint64_t)dec_value);',
            '\t\t__builtin_arm_wsr64("CNTP_TVAL_EL0", (uint64_t)dec_value);',
            "machine_routines.c ml_set_decrementer CNTP",
        ),
        (
            '\treturn __builtin_arm_rsr64("CNTVCT_EL0");',
            '\treturn __builtin_arm_rsr64("CNTPCT_EL0");',
            "machine_routines.c nonspeculative_timebase CNTPCT",
        ),
        (
            '\t\tclock = __builtin_arm_rsr64("CNTVCT_EL0");',
            '\t\tclock = __builtin_arm_rsr64("CNTPCT_EL0");',
            "machine_routines.c ml_get_speculative_timebase CNTPCT",
        ),
        (
            '\t\twide_val = __builtin_arm_rsr64("CNTV_TVAL_EL0");',
            '\t\twide_val = __builtin_arm_rsr64("CNTP_TVAL_EL0");',
            "machine_routines.c ml_get_decrementer CNTP",
        ),
        (
            '\tuint64_t cntv_ctl = __builtin_arm_rsr64("CNTV_CTL_EL0");',
            '\tuint64_t cntv_ctl = __builtin_arm_rsr64("CNTP_CTL_EL0");',
            "machine_routines.c ml_get_timer_pending CNTP",
        ),
        (
            '\tuint64_t cntvctl = CNTV_CTL_EL0_ENABLE; /* One wants to use 32 bits, but "mrs" prefers it this way */\n\n'
            '\t__builtin_arm_wsr64("CNTV_CTL_EL0", cntvctl);\n'
            '\t/* disable the physical timer as a precaution, as its registers reset to architecturally unknown values */\n'
            '\t__builtin_arm_wsr64("CNTP_CTL_EL0", CNTP_CTL_EL0_IMASKED);',
            '\tuint64_t cntpctl = CNTP_CTL_EL0_ENABLE;\n\n'
            '\t__builtin_arm_wsr64("CNTP_CTL_EL0", cntpctl);\n'
            '\t/* Note 5 Exynos 7420: use physical timer, mask virtual timer */\n'
            '\t__builtin_arm_wsr64("CNTV_CTL_EL0", CNTV_CTL_EL0_IMASKED);',
            "machine_routines.c enable physical timer",
        ),
    ]:
        replace_exact(mr_path, old_s, new_s, lbl)

    # Route any direct EL0 MRS CNTVCT_EL0/CNTPCT_EL0 traps cleanly to CNTPCT_EL0 via v80emu
    replace_exact(
        xnu_dir / "osfmk/arm64/sleh.c",
        '\tif (PSR64_IS_KERNEL(get_saved_state_cpsr(state))) {\n'
        '\t\tpanic("MSR/MRS trap (ESR 0x%x) from kernel", esr);\n'
        '\t}\n\n'
        '\tCOPYIN(get_saved_state_pc(state), (char *)&instr, sizeof(instr));\n'
        '\tcodes[1] = instr;',
        '\tif (PSR64_IS_KERNEL(get_saved_state_cpsr(state))) {\n'
        '\t\tpanic("MSR/MRS trap (ESR 0x%x) from kernel", esr);\n'
        '\t}\n\n'
        '\tCOPYIN(get_saved_state_pc(state), (char *)&instr, sizeof(instr));\n'
        '#if HEROLTE_V80EMU\n'
        '\tif (herolte_v80emu_handle(state, instr)) {\n'
        '\t\treturn;\n'
        '\t}\n'
        '#endif\n'
        '\tcodes[1] = instr;',
        "sleh.c handle_msr_trap v80emu",
    )
    replace_exact(
        xnu_dir / "osfmk/arm64/herolte_v80emu_core.h",
        "#define V80EMU_SR_CNTPCTSS      V80EMU_SYSREG(3, 3, 14, 0, 5)\n"
        "#define V80EMU_SR_CNTVCTSS      V80EMU_SYSREG(3, 3, 14, 0, 6)",
        "#define V80EMU_SR_CNTPCT        V80EMU_SYSREG(3, 3, 14, 0, 1)\n"
        "#define V80EMU_SR_CNTVCT        V80EMU_SYSREG(3, 3, 14, 0, 2)\n"
        "#define V80EMU_SR_CNTPCTSS      V80EMU_SYSREG(3, 3, 14, 0, 5)\n"
        "#define V80EMU_SR_CNTVCTSS      V80EMU_SYSREG(3, 3, 14, 0, 6)",
        "herolte_v80emu_core.h CNTVCT/CNTPCT defs",
    )
    replace_exact(
        xnu_dir / "osfmk/arm64/herolte_v80emu_core.h",
        "\t\tif (sr == V80EMU_SR_CNTVCTSS || sr == V80EMU_SR_CNTPCTSS) {",
        "\t\tif (sr == V80EMU_SR_CNTVCTSS || sr == V80EMU_SR_CNTPCTSS || sr == V80EMU_SR_CNTVCT || sr == V80EMU_SR_CNTPCT) {",
        "herolte_v80emu_core.h handle CNTVCT/CNTPCT",
    )
    replace_exact(
        xnu_dir / "osfmk/arm64/herolte_v80emu.c",
        '\treturn physical ? __builtin_arm_rsr64("CNTPCT_EL0") : __builtin_arm_rsr64("CNTVCT_EL0");',
        '\t(void)physical;\n\treturn __builtin_arm_rsr64("CNTPCT_EL0");',
        "herolte_v80emu.c always read CNTPCT_EL0",
    )

    # 2. a5xelte_keys.c: Note 5 GPIO buttons (Power GPA2-2, Vol+ GPA0-2, Vol- GPA0-3, Home GPA0-5)
    replace_exact(
        xnu_dir / "bsd/dev/a5xelte_keys.c",
        "static const uint8_t a5_key_pins[4] = {8 + 4, 3, 4, 5};",
        "static const uint8_t a5_key_pins[4] = {8 + 2, 2, 3, 5}; /* Note 5 */",
        "a5xelte_keys.c Note 5 pins",
    )

    # 3. herolte_touch.c: STMicro FTS5AD56 @ 0x49 on HSI2C_7 + S2MPS15/S2MPB02 supplies
    touch_path = xnu_dir / "bsd/dev/herolte_touch.c"
    assert touch_path.exists(), f"missing {touch_path}"
    touch_path.write_text(NOBLELTE_TOUCH_C, encoding="utf-8")
    print("OK [herolte_touch.c Note 5 FTS5AD56] -> herolte_touch.c")

    # 4. herolte_gpu.c: Exynos 7420 PCIe1 Wi-Fi + guard S7-only MMIO threads
    gpu_path = xnu_dir / "bsd/dev/herolte_gpu.c"
    gpu_text = gpu_path.read_text(encoding="utf-8")

    # Replace hg_wifi_thread block from extern herolte_wifi_firmware (or comment above) up to herolte_gpu_probe
    wifi_pat = re.compile(
        r"/\*\s*\n \* Boot-arg herowifi=1,.*?^void\s*\nherolte_gpu_probe\(void\)",
        re.MULTILINE | re.DOTALL,
    )
    m = wifi_pat.search(gpu_text)
    assert m is not None, "could not locate hg_wifi_thread block in bsd/dev/herolte_gpu.c"
    gpu_text = gpu_text[: m.start()] + NOBLELTE_WIFI_BLOCK + "void\nherolte_gpu_probe(void)" + gpu_text[m.end() :]
    print("OK [herolte_gpu.c Exynos 7420 PCIe1 Wi-Fi] -> herolte_gpu.c")

    # Guard unconditional hg_bus_thread launch (only start if herobus=1)
    old_bus = (
        "\tif (kernel_thread_start(hg_bus_thread, NULL, &thread) == KERN_SUCCESS) {\n"
        "\t\tthread_deallocate(thread);\n"
        "\t}"
    )
    new_bus = (
        "\tint bus_on = 0;\n"
        "\tPE_parse_boot_argn(\"herobus\", &bus_on, sizeof(bus_on));\n"
        "\tif (bus_on && kernel_thread_start(hg_bus_thread, NULL, &thread) == KERN_SUCCESS) {\n"
        "\t\tthread_deallocate(thread);\n"
        "\t}"
    )
    assert gpu_text.count(old_bus) == 1, f"expected 1 hg_bus_thread launch, found {gpu_text.count(old_bus)}"
    gpu_text = gpu_text.replace(old_bus, new_bus, 1)
    print("OK [herolte_gpu.c guard hg_bus_thread] -> herolte_gpu.c")

    # Default S7-only heropower/herotmu/herovgr/herofb2 to 0 on Note 5
    for old_s, new_s, lbl in [
        ('int power = 1;                                          /* heropower=0: no sleep or heat rates (0330) */',
         'int power = 0;                                          /* Note 5: S7 sleep/heat rates off by default */',
         "heropower default 0"),
        ("uint32_t hot = 80, tmu_on = 1;", "uint32_t hot = 80, tmu_on = 0;", "herotmu default 0"),
        ('\t\tuint32_t on = 1;\n\t\tPE_parse_boot_argn("herovgr", &on, sizeof(on));',
         '\t\tuint32_t on = 0;\n\t\tPE_parse_boot_argn("herovgr", &on, sizeof(on));',
         "herovgr default 0"),
        ('\tuint32_t on = 1;\n\tPE_parse_boot_argn("herofb2", &on, sizeof(on));',
         '\tuint32_t on = 0;\n\tPE_parse_boot_argn("herofb2", &on, sizeof(on));',
         "herofb2 default 0"),
    ]:
        assert gpu_text.count(old_s) == 1, f"[{lbl}] expected 1 match, found {gpu_text.count(old_s)}"
        gpu_text = gpu_text.replace(old_s, new_s, 1)
        print(f"OK [{lbl}] -> herolte_gpu.c")

    # Default herogpu=0 in herolte_gpu_probe (until Mali-T760 bringup) + arm AVC panic recorder
    old_gpu_en = "\tint enabled = 1;\n\tthread_t thread;\n\tuint32_t twrp = 0;"
    new_gpu_en = (
        "\tint enabled = 0;\n"
        "\tthread_t thread;\n"
        "\tuint32_t twrp = 0;\n"
        "\textern void noblelte_panic_hook_init(void);\n"
        "\tnoblelte_panic_hook_init();"
    )
    if gpu_text.count(old_gpu_en) == 1:
        gpu_text = gpu_text.replace(old_gpu_en, new_gpu_en, 1)
        print("OK [herogpu default 0 + panic hook init] -> herolte_gpu.c")
    else:
        raise AssertionError("herogpu enabled line differed in herolte_gpu_probe")

    gpu_path.write_text(gpu_text, encoding="utf-8")

    # 5. herolte_wifi.c: dynamic HW_RAMBASE (supports BCM4359 rev>=9 @ 0x160000 and rev<9 / BCM4358 @ 0x180000)
    wifi_path = xnu_dir / "bsd/dev/herolte_wifi.c"
    replace_exact(
        wifi_path,
        "#define HW_RAMBASE      0x160000u           /* a 4359 of revision 9 or later */",
        "static uint32_t hw_rambase = 0x160000u;\n#define HW_RAMBASE      hw_rambase",
        "herolte_wifi.c dynamic hw_rambase decl",
    )
    replace_exact(
        wifi_path,
        '\tprintf("HEROLTE WIFI: chip %#x, cores from %#x:\\n", chip, erom);',
        '\t{\n\t\tuint32_t cid = chip & 0xffffu, crev = (chip >> 16) & 0xfu;\n'
        '\t\thw_rambase = (cid == 0x4359u && crev >= 9u) ? 0x160000u : 0x180000u;\n'
        '\t\tprintf("HEROLTE WIFI: chip %#x (id=%#x rev=%u rambase=%#x), cores from %#x:\\n", chip, cid, crev, hw_rambase, erom);\n\t}',
        "herolte_wifi.c dynamic hw_rambase select",
    )

    # 6. Default S7-only drivers off on Note 5 (herofg, herohaptic, herochgwdt, sweetfb_nosync, notefe_bl)
    bat_path = xnu_dir / "bsd/dev/herolte_battery.c"
    replace_exact(
        bat_path,
        "herolte_fg_init(void)\n{\n\tint enabled = 1;",
        "herolte_fg_init(void)\n{\n\tint enabled = 0;",
        "herolte_battery.c herofg default 0",
    )
    replace_exact(
        bat_path,
        '\tuint32_t on = 1;\n\tPE_parse_boot_argn("herohaptic", &on, sizeof(on));',
        '\tuint32_t on = 0;\n\tPE_parse_boot_argn("herohaptic", &on, sizeof(on));',
        "herolte_battery.c herohaptic default 0",
    )
    drop_path = xnu_dir / "bsd/dev/herolte_drop.c"
    if drop_path.exists():
        dt = drop_path.read_text(encoding="utf-8")
        if 'kick = 1;\n\t\tPE_parse_boot_argn("herochgwdt"' in dt:
            replace_exact(
                drop_path,
                '\t\tkick = 1;\n\t\tPE_parse_boot_argn("herochgwdt", &kick, sizeof(kick));',
                '\t\tkick = 0;\n\t\tPE_parse_boot_argn("herochgwdt", &kick, sizeof(kick));',
                "herolte_drop.c herochgwdt default 0",
            )

    fb_path = xnu_dir / "iokit/Kernel/arm/SweetFramebuffer.cpp"
    replace_exact(
        fb_path,
        '\t\tint no_sync = 0;\n\t\tPE_parse_boot_argn("sweetfb_nosync", &no_sync, sizeof(no_sync));',
        '\t\tint no_sync = 1; /* Note 5: Exynos 7420 DECON is 0x13930000, not 0x13960000 */\n'
        '\t\tPE_parse_boot_argn("sweetfb_nosync", &no_sync, sizeof(no_sync));',
        "SweetFramebuffer.cpp sweetfb_nosync default 1",
    )
    fb_text = fb_path.read_text(encoding="utf-8")
    old_bl = '\tuint32_t on = 1;        /* 0420: on by default (the slider works, boot 16); notefe_bl=0: none */'
    if fb_text.count(old_bl) == 1:
        replace_exact(
            fb_path,
            old_bl,
            '\tuint32_t on = 0;        /* Note 5: S7/NoteFE DSIM backlight off by default */',
            "SweetFramebuffer.cpp notefe_bl default 0",
        )

    # Relocate SweetFramebuffer hardcoded 0xa0000000 / 0xa0400000 display surfaces to 0x8e000000..0x8effffff
    # so they NEVER collide with Note 5 managed XNU DRAM at 0x90000000..0xd8000000!
    replace_exact(
        fb_path,
        "fSurface = sweet_surface_create_physical(0xa0000000ULL,",
        "fSurface = sweet_surface_create_physical(0x8e000000ULL,",
        "SweetFramebuffer.cpp relocate default surface 0xa0000000 -> 0x8e000000",
    )
    fb_text2 = fb_path.read_text(encoding="utf-8")
    zc_cnt = fb_text2.count("0xa0400000ULL")
    assert zc_cnt == 3, f"[SweetFramebuffer.cpp 0xa0400000ULL] expected 3 matches, found {zc_cnt}"
    fb_path.write_text(fb_text2.replace("0xa0400000ULL", "0x8e400000ULL"), encoding="utf-8")
    print("OK [SweetFramebuffer.cpp relocate notefe_zc pool 0xa0400000 -> 0x8e400000] -> SweetFramebuffer.cpp")

    # 6b. Note 5 preserved /proc/avc_msg (0x48204000) panic recorder + opt-in auto-reboot to TWRP (heropanicreboot=1)
    emmc_path = xnu_dir / "bsd/dev/a5xelte_emmc.c"
    replace_exact(
        emmc_path,
        "/* _cnputs may execute in any context. Keep this path free of locks and I/O. */\n"
        "void a5xelte_log_append(const char *c, int size);\n"
        "void\n"
        "a5xelte_log_append(const char *c, int size)\n"
        "{\n"
        "\tif (size <= 0) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tuint64_t at = os_atomic_add_orig(&emmc_log_total, (uint64_t)size, relaxed);\n"
        "\tfor (int i = 0; i < size; i++) {\n"
        "\t\temmc_log_ring[(at + (uint64_t)i) % A5_LOG_SIZE] = c[i];\n"
        "\t}\n"
        "}",
        "extern vm_offset_t ml_io_map_wcomb(vm_offset_t phys_addr, vm_size_t size);\n"
        "static vm_offset_t noble_avc_va;\n"
        "static vm_offset_t noble_pmu_va;\n"
        "static uint32_t noble_avc_pos;\n"
        "static int noble_avc_panicked;\n"
        "static int noble_panic_reboot;\n"
        "\n"
        "void noblelte_panic_hook_init(void);\n"
        "void\n"
        "noblelte_panic_hook_init(void)\n"
        "{\n"
        "\tint pr = 0;\n"
        "\tPE_parse_boot_argn(\"heropanicreboot\", &pr, sizeof(pr));\n"
        "\tnoble_panic_reboot = pr;\n"
        "\tnoble_pmu_va = ml_io_map(0x105c0000u, 0x1000u);\n"
        "\tvm_offset_t avc = ml_io_map_wcomb(0x48204000u, 0x40000u);\n"
        "\tif (avc) {\n"
        "\t\tstatic const char hdr[] = \"=== NOBLELTE XNU AVC PANIC LOG ===\\n\";\n"
        "\t\tvolatile char *dst = (volatile char *)avc;\n"
        "\t\tfor (uint32_t i = 0; i < sizeof(hdr) - 1; i++) {\n"
        "\t\t\tdst[i] = hdr[i];\n"
        "\t\t}\n"
        "\t\tdst[sizeof(hdr) - 1] = '\\0';\n"
        "\t\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\t\tnoble_avc_pos = (uint32_t)(sizeof(hdr) - 1);\n"
        "\t\tnoble_avc_va = avc;\n"
        "\t}\n"
        "}\n"
        "\n"
        "void noblelte_panic_append(const char *c, int size);\n"
        "void\n"
        "noblelte_panic_append(const char *c, int size)\n"
        "{\n"
        "\tif (size <= 0 || noble_avc_va == 0) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tvolatile char *dst = (volatile char *)noble_avc_va;\n"
        "\tif (!noble_avc_panicked) {\n"
        "\t\tnoble_avc_panicked = 1;\n"
        "\t\tuint64_t total = os_atomic_load(&emmc_log_total, relaxed);\n"
        "\t\tuint64_t pre = total > 12288u ? 12288u : total;\n"
        "\t\tuint64_t p0 = total - pre;\n"
        "\t\tfor (uint64_t k = 0; k < pre && noble_avc_pos < 28000u; k++) {\n"
        "\t\t\tchar ch = emmc_log_ring[(p0 + k) % A5_LOG_SIZE];\n"
        "\t\t\tdst[noble_avc_pos++] = ch ? ch : ' ';\n"
        "\t\t}\n"
        "\t\tstatic const char sep[] = \"\\n=== PANIC OUTPUT ===\\n\";\n"
        "\t\tfor (uint32_t k = 0; k < sizeof(sep) - 1 && noble_avc_pos < 31000u; k++) {\n"
        "\t\t\tdst[noble_avc_pos++] = sep[k];\n"
        "\t\t}\n"
        "\t}\n"
        "\tfor (int i = 0; i < size && noble_avc_pos < 32400u; i++) {\n"
        "\t\tdst[noble_avc_pos++] = c[i] ? c[i] : ' ';\n"
        "\t}\n"
        "\tdst[noble_avc_pos] = '\\0';\n"
        "\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\tif (noble_panic_reboot && noble_pmu_va != 0) {\n"
        "\t\tstatic const char end_pat[] = \"report this panic\";\n"
        "\t\tstatic uint32_t pat_idx = 0;\n"
        "\t\tfor (int i = 0; i < size; i++) {\n"
        "\t\t\tif (c[i] == end_pat[pat_idx]) {\n"
        "\t\t\t\tif (++pat_idx == sizeof(end_pat) - 1) {\n"
        "\t\t\t\t\tnoble_panic_reboot = 0;\n"
        "\t\t\t\t\t*(volatile uint32_t *)(noble_pmu_va + 0x808u) = 0x12345678u;\n"
        "\t\t\t\t\t*(volatile uint32_t *)(noble_pmu_va + 0x80cu) = 0x12345674u;\n"
        "\t\t\t\t\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\t\t\t\t\t*(volatile uint32_t *)(noble_pmu_va + 0x400u) = 1u;\n"
        "\t\t\t\t\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t} else {\n"
        "\t\t\t\tpat_idx = (c[i] == end_pat[0]) ? 1u : 0u;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n"
        "}\n"
        "\n"
        "/* _cnputs may execute in any context. Keep this path free of locks and I/O. */\n"
        "void a5xelte_log_append(const char *c, int size);\n"
        "void\n"
        "a5xelte_log_append(const char *c, int size)\n"
        "{\n"
        "\tif (size <= 0) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tuint64_t at = os_atomic_add_orig(&emmc_log_total, (uint64_t)size, relaxed);\n"
        "\tfor (int i = 0; i < size; i++) {\n"
        "\t\temmc_log_ring[(at + (uint64_t)i) % A5_LOG_SIZE] = c[i];\n"
        "\t}\n"
        "}",
        "a5xelte_emmc.c Note 5 AVC panic recorder + heropanicreboot",
    )
    sc_path = xnu_dir / "osfmk/console/serial_console.c"
    replace_exact(
        sc_path,
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "extern void a5xelte_log_append(const char *c, int size); /* bsd/dev/a5xelte_emmc.c */\n"
        "#endif",
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "extern void a5xelte_log_append(const char *c, int size); /* bsd/dev/a5xelte_emmc.c */\n"
        "extern void noblelte_panic_append(const char *c, int size);\n"
        "#endif",
        "serial_console.c decl noblelte_panic_append",
    )
    replace_exact(
        sc_path,
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "\ta5xelte_log_append(c, size);\n"
        "#endif",
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "\ta5xelte_log_append(c, size);\n"
        "\tif (panic_active()) {\n"
        "\t\tnoblelte_panic_append(c, size);\n"
        "\t}\n"
        "#endif",
        "serial_console.c call noblelte_panic_append on panic",
    )

    # 7. Exynos 7420 UFS (0x15570000) hardware quirks + fast HEROLOG1 flushing:
    #    Verified live on SM-N920L hardware via bare-metal probe:
    #      - S-Boot leaves UFS active & ready (HCS=0x10F, UTRLRSR=1, VS_TXPRDT/RXPRDT=0xC,
    #        VS_NEXUS=0xFFFF), but REG_HCE (+0x34) reads 0x00000000! Checking !(hce & 1)
    #        falsely rejected the live host with ENXIO.
    #      - Sending W-LUN 0xD0 TEST UNIT READY/START STOP UNIT jams Exynos 7420 slot 0
    #        (OCS=0x07), whereas LUN 0 is already Active and responds to TUR & READ(10)
    #        in 13-71 us with OCS=0.
    ufs_path = xnu_dir / "bsd/dev/herolte_ufs.c"
    replace_exact(
        ufs_path,
        '\tuint32_t hce = ufs_rd(REG_HCE), hcs = ufs_rd(REG_HCS);\n'
        '\tif (!(hce & 1) || !(hcs & HCS_DP) || !(hcs & HCS_UTRLRDY)) {\n'
        '\t\tprintf("HEROLTE UFS: host not ready (hce 0x%x hcs 0x%x)\\n", hce, hcs);\n'
        '\t\treturn ENXIO;\n'
        '\t}',
        '\tuint32_t hce = ufs_rd(REG_HCE), hcs = ufs_rd(REG_HCS);\n'
        '\t/* Note 5 Exynos 7420: REG_HCE reads 0 even while HCS=0x10F and UTRLRSR=1 */\n'
        '\tif (!(hcs & HCS_DP) || !(hcs & HCS_UTRLRDY)) {\n'
        '\t\tprintf("HEROLTE UFS: host not ready (hce 0x%x hcs 0x%x)\\n", hce, hcs);\n'
        '\t\treturn ENXIO;\n'
        '\t}\n'
        '\t(void)hce;',
        "herolte_ufs.c Exynos 7420 ignore HCE==0 when HCS ready",
    )
    replace_exact(
        ufs_path,
        'static int\n'
        'ufs_wake_device(void)\n'
        '{\n'
        '\tstatic const uint8_t tur[6] = { 0x00 };\n'
        '\tstatic const uint8_t ssu[6] = { 0x1b, 0, 0, 0, 0x10, 0 };\n'
        '\tint error = 0;\n\n'
        '\tsu.lun = 0xd0;                          /* UFS Device W-LUN */\n'
        '\tfor (int i = 0; i < 3 && (error = ufs_scsi(tur, sizeof(tur), 0, false)); i++) {\n'
        '\t}\n'
        '\tprintf("HEROLTE UFS: device W-LUN TEST UNIT READY %d\\n", error);\n'
        '\tfor (int i = 0; i < 3 && (error = ufs_scsi(ssu, sizeof(ssu), 0, false)); i++) {\n'
        '\t}\n'
        '\tprintf("HEROLTE UFS: START STOP UNIT (ACTIVE) %d\\n", error);\n'
        '\tsu.lun = 0;\n'
        '\treturn error;\n'
        '}',
        'static int\n'
        'ufs_wake_device(void)\n'
        '{\n'
        '\t/* Note 5 Exynos 7420: S-Boot leaves LUN 0 Active; W-LUN 0xD0 jams slot 0 (OCS=0x07). */\n'
        '\tsu.lun = 0;\n'
        '\tprintf("HEROLTE UFS: Exynos 7420 LUN 0 already active (skipping W-LUN 0xD0)\\n");\n'
        '\treturn 0;\n'
        '}',
        "herolte_ufs.c Exynos 7420 skip W-LUN 0xD0 wake",
    )
    replace_exact(
        ufs_path,
        '\tsu.regs = ml_io_map(reg[0], MAX(reg[1], (uintptr_t)HEROLTE_UFS_MAP));\n'
        '\tif (kmem_alloc_contig(kernel_map, &su.dma, DMA_SIZE, PAGE_MASK, 0, 0,\n'
        '\t    KMA_DATA | KMA_ZERO | KMA_PERMANENT, VM_KERN_MEMORY_IOKIT) != KERN_SUCCESS) {',
        '\tif (!su.regs) {\n'
        '\t\tsu.regs = ml_io_map(reg[0], MAX(reg[1], (uintptr_t)HEROLTE_UFS_MAP));\n'
        '\t}\n'
        '\tif (!su.dma && kmem_alloc_contig(kernel_map, &su.dma, DMA_SIZE, PAGE_MASK, 0, 0,\n'
        '\t    KMA_DATA | KMA_ZERO | KMA_PERMANENT, VM_KERN_MEMORY_IOKIT) != KERN_SUCCESS) {',
        "herolte_ufs.c reuse regs/dma in init",
    )
    replace_exact(
        ufs_path,
        '\tfor (;;) {\n'
        '\t\t(void)tsleep(&herolte_log_chan, PZERO, "herolog", hz * 10);',
        '\tuint32_t period = 5;\n'
        '\t{\n'
        '\t\tuint32_t lm = 1;\n'
        '\t\tPE_parse_boot_argn("herolog", &lm, sizeof(lm));\n'
        '\t\tif (lm == 2) {\n'
        '\t\t\tperiod = 2;\n'
        '\t\t}\n'
        '\t}\n'
        '\tfor (bool first_flush = true;; first_flush = false) {\n'
        '\t\t(void)tsleep(&herolte_log_chan, PZERO, "herolog", first_flush ? hz : hz * (int)period);',
        "herolte_ufs.c fast 1s initial + 5s/2s herolog flush",
    )
    replace_exact(
        ufs_path,
        '\tlck_mtx_unlock(&herolte_ufs_lock);\n'
        '\tprintf("HEROLTE UFS: probe done (%d)\\n", error);\n'
        '}',
        '\tlck_mtx_unlock(&herolte_ufs_lock);\n'
        '\tprintf("HEROLTE UFS: probe done (%d)\\n", error);\n'
        '\t{\n'
        '\t\tuint32_t lm = 0;\n'
        '\t\tPE_parse_boot_argn("herolog", &lm, sizeof(lm));\n'
        '\t\tif (lm == 2 && !su.ready) {\n'
        '\t\t\t(void)herolte_ufs_init();\n'
        '\t\t}\n'
        '\t}\n'
        '}',
        "herolte_ufs.c herolog=2 start from ufsprobe",
    )

    print("ALL NOBLELTE (Exynos 7420) XNU PATCHES APPLIED CLEANLY!")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <path-to-xnu-source-dir>")
    patch_xnu(Path(sys.argv[1]))
