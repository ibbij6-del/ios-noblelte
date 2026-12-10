/*
 * noblelte-autorun: Note 5 (SM-N920L) iOS 16 stability, audio, 15s lock & BT setup.
 * Run as root at boot by com.herolte.autorun (/private/var/herolte/autorun).
 */
#include <CoreFoundation/CoreFoundation.h>
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <unistd.h>
#include <zlib.h>

extern int proc_listallpids(void *buffer, int buffersize);
extern int proc_name(int pid, void *buffer, uint32_t buffersize);
static void restart_proc(const char *target);

#define DROP_DIR "/private/var/herolte/"

static void
say(const char *fmt, ...)
{
	char buf[200];
	va_list ap;
	va_start(ap, fmt);
	vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);

	int fd = open("/dev/hakios-audio", O_WRONLY);
	if (fd >= 0) {
		(void)ioctl(fd, _IOW('r', 2, char[200]), buf);
		close(fd);
	}
	FILE *f = fopen(DROP_DIR "autorun.log", "a");
	if (f) {
		fputs(buf, f);
		fclose(f);
	}
}

static int
copy_file(const char *from, const char *to, mode_t mode)
{
	char buf[32768];
	int in = open(from, O_RDONLY);
	if (in < 0) {
		return -1;
	}
	int out = open(to, O_WRONLY | O_CREAT | O_TRUNC, mode);
	if (out < 0) {
		close(in);
		return -1;
	}
	ssize_t n;
	int err = 0;
	while ((n = read(in, buf, sizeof(buf))) > 0) {
		if (write(out, buf, (size_t)n) != n) {
			err = -1;
			break;
		}
	}
	(void)fchmod(out, mode);
	close(out);
	close(in);
	return err;
}

static int
disable_bt_audio(void)
{
	const char *from = "/System/Library/Audio/Plug-Ins/HAL/BTAudioHALPlugin.driver";
	if (access(from, F_OK) != 0) {
		return 0;
	}
	(void)mkdir("/System/Library/Audio/Plug-Ins/HAL.disabled", 0755);
	int rc = rename(from, "/System/Library/Audio/Plug-Ins/HAL.disabled/BTAudioHALPlugin.driver");
	say("noblelte-autorun: moved BTAudioHALPlugin.driver rc=%d errno=%d\n", rc, rc ? errno : 0);
	return rc == 0 ? 1 : 0;
}

static void
disable_heat_daemons(void)
{
	static const char *const plists[] = {
		"com.apple.coreduetd.plist",
		"com.apple.biomed.plist",
		"com.apple.dasd.plist",
		"com.apple.chronod.plist",
	};
	(void)mkdir("/System/Library/LaunchDaemons.disabled", 0755);
	unsigned moved = 0;
	for (size_t i = 0; i < sizeof(plists) / sizeof(plists[0]); i++) {
		char src[256], dst[256];
		snprintf(src, sizeof(src), "/System/Library/LaunchDaemons/%s", plists[i]);
		snprintf(dst, sizeof(dst), "/System/Library/LaunchDaemons.disabled/%s", plists[i]);
		if (access(src, F_OK) == 0 && rename(src, dst) == 0) {
			moved++;
		}
	}
	if (moved > 0) {
		say("noblelte-autorun: moved %u heat LaunchDaemon plists to LaunchDaemons.disabled\n", moved);
	}
}

static int
install_audio_plugin(void)
{
	const char *src_bin = DROP_DIR "audio/HakiosAudio";
	const char *src_plist = DROP_DIR "audio/Info.plist";
	const char *dst_dir = "/System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver";
	const char *dst_bin = "/System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver/HakiosAudio";
	const char *dst_plist = "/System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver/Info.plist";
	struct stat s_in, s_out;

	if (stat(src_bin, &s_in) != 0) {
		say("noblelte-autorun: no %s in drop zone\n", src_bin);
		return 0;
	}
	if (stat(dst_bin, &s_out) == 0 && s_out.st_size == s_in.st_size && s_out.st_mtime >= s_in.st_mtime &&
	    access(dst_plist, F_OK) == 0) {
		say("noblelte-autorun: HakiosAudio.driver already up to date (%lld B)\n", (long long)s_out.st_size);
		return 0;
	}
	(void)mkdir(dst_dir, 0755);
	int r1 = copy_file(src_bin, dst_bin, 0755);
	int r2 = copy_file(src_plist, dst_plist, 0644);
	say("noblelte-autorun: installed HakiosAudio.driver bin=%d plist=%d (%lld B)\n",
	    r1, r2, (long long)s_in.st_size);
	return (r1 == 0 && r2 == 0) ? 1 : 0;
}

static void
write_disabled_jobs(void)
{
	static const char *const jobs[] = {
		"com.apple.ReportCrash",
		"com.apple.analyticsd",
		"com.apple.aggregated",
		"com.apple.homed",
		"com.apple.cloudd",
		"com.apple.searchd",
		"com.apple.voicemail.vmd",
		"com.apple.fairplayd.H2",
		"com.apple.healthd",
		"com.apple.remindd",
		"com.apple.email.maild",
		"com.apple.siriinferenced",
		"com.apple.siriknowledged",
		"com.apple.siriactionsd",
		"com.apple.assistantd",
		"com.apple.financed",
		"com.apple.fitcore",
		"com.apple.fitnesscoachingd",
		"com.apple.triald",
		"com.apple.mediaanalysisd",
		"com.apple.itunescloudd",
		"com.apple.Maps.mapspushd",
		"com.apple.navd",
		"com.apple.ap.adprivacyd",
		"com.apple.ap.promotedcontentd",
		"com.apple.amsengagementd",
		"com.apple.watchlistd",
		"com.apple.icloud.searchpartyd",
		"com.apple.dt.remotepairingdeviced",
		"com.apple.atc",
		"com.apple.maps.destinationd",
		"com.apple.wifianalyticsd",
		"com.apple.osanalytics.osanalyticshelper",
		"com.apple.wifip2pd",
		"com.apple.awdd",
		"com.apple.proactived",
		"com.apple.duetexpertd",
		"com.apple.suggestd",
		"com.apple.knowledge-agent",
		"com.apple.photoanalysisd",
		"com.apple.tipsd",
		"com.apple.newsd",
		"com.apple.bookassetd",
		"com.apple.networkserviceproxy",
		"com.apple.mobileassetd",
		"com.apple.PerfPowerServices",
		"com.apple.findmylocated",
		"com.apple.nehelper",
		"com.apple.passd",
		"com.apple.cryptexd",
		"com.apple.coreduetd",
		"com.apple.biomed",
		"com.apple.dasd",
		"com.apple.chronod",
		"com.apple.identityservicesd",
		"com.apple.contextstored",
	};
	(void)mkdir("/private/var/db/com.apple.xpc.launchd", 0755);
	FILE *f = fopen("/private/var/db/com.apple.xpc.launchd/disabled.plist", "w");
	if (!f) {
		say("noblelte-autorun: failed to write disabled.plist errno=%d\n", errno);
		return;
	}
	fputs("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<plist version=\"1.0\">\n<dict>\n", f);
	for (size_t i = 0; i < sizeof(jobs) / sizeof(jobs[0]); i++) {
		fprintf(f, "\t<key>%s</key>\n\t<true/>\n", jobs[i]);
	}
	fputs("</dict>\n</plist>\n", f);
	fclose(f);
	say("noblelte-autorun: wrote %zu disabled launchd jobs\n", sizeof(jobs) / sizeof(jobs[0]));
}

static void
configure_ui_and_autolock(void)
{
	int secs = 15;
	int dark = 2;
	CFNumberRef n15 = CFNumberCreate(kCFAllocatorDefault, kCFNumberIntType, &secs);
	CFNumberRef n2 = CFNumberCreate(kCFAllocatorDefault, kCFNumberIntType, &dark);

	/* Reduce Transparency + Reduce Motion for much smoother CPU-rendered UI */
	CFPreferencesSetValue(CFSTR("EnhancedBackgroundContrastEnabled"), kCFBooleanTrue,
	    CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	CFPreferencesSetValue(CFSTR("EnhanceBackgroundContrastEnabled"), kCFBooleanTrue,
	    CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	CFPreferencesSetValue(CFSTR("ReduceMotionEnabled"), kCFBooleanTrue,
	    CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	(void)CFPreferencesSynchronize(CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);

	/* Dark Mode + dark AMOLED wallpaper appearance */
	CFPreferencesSetValue(CFSTR("AppleInterfaceStyle"), CFSTR("Dark"),
	    kCFPreferencesAnyApplication, CFSTR("mobile"), kCFPreferencesAnyHost);
	(void)CFPreferencesSynchronize(kCFPreferencesAnyApplication, CFSTR("mobile"), kCFPreferencesAnyHost);
	if (n2) {
		CFPreferencesSetValue(CFSTR("UIUserInterfaceStyle"), n2,
		    CFSTR("com.apple.uikitservices"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFPreferencesSetValue(CFSTR("UIUserInterfaceStyleMode"), n2,
		    CFSTR("com.apple.uikitservices"), CFSTR("mobile"), kCFPreferencesAnyHost);
		(void)CFPreferencesSynchronize(CFSTR("com.apple.uikitservices"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFPreferencesSetValue(CFSTR("UIUserInterfaceStyle"), n2,
		    CFSTR("com.apple.UIKit"), CFSTR("mobile"), kCFPreferencesAnyHost);
		(void)CFPreferencesSynchronize(CFSTR("com.apple.UIKit"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFRelease(n2);
	}

	if (n15) {
		CFPreferencesSetValue(CFSTR("SBAutoLockTime"), n15,
		    CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFPreferencesSetValue(CFSTR("SBDarkModeEnabled"), kCFBooleanTrue,
		    CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesAnyHost);
		(void)CFPreferencesSynchronize(CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFRelease(n15);
	}
	/* Clear bright cached Lock/Home bitmaps so Dark Mode non-strain AMOLED wallpaper applies */
	(void)unlink("/private/var/mobile/Library/SpringBoard/LockBackground.cpbitmap");
	(void)unlink("/private/var/mobile/Library/SpringBoard/HomeBackground.cpbitmap");
	say("noblelte-autorun: Dark Mode + Reduce Motion/Transparency on, SBAutoLockTime=15s\n");
}

static void
mkdir_p(const char *path)
{
	char tmp[1024];
	size_t len = strlen(path);
	if (len == 0 || len >= sizeof(tmp)) {
		return;
	}
	memcpy(tmp, path, len + 1);
	for (char *p = tmp + 1; *p; p++) {
		if (*p == '/') {
			*p = '\0';
			(void)mkdir(tmp, 0755);
			*p = '/';
		}
	}
	(void)mkdir(tmp, 0755);
}

static uint16_t
rd16(const uint8_t *p)
{
	return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t
rd32(const uint8_t *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int
install_ipa(void)
{
	const char *ipa = DROP_DIR "wa.ipa";
	struct stat st;
	if (stat(ipa, &st) != 0 || st.st_size < 64) {
		return 0;
	}
	void *zl = dlopen("/usr/lib/libz.1.dylib", RTLD_LAZY);
	if (!zl) {
		say("noblelte-autorun: dlopen libz failed\n");
		return 0;
	}
	int (*fn_init2)(z_streamp, int, const char *, int) = dlsym(zl, "inflateInit2_");
	int (*fn_inflate)(z_streamp, int) = dlsym(zl, "inflate");
	int (*fn_end)(z_streamp) = dlsym(zl, "inflateEnd");
	if (!fn_init2 || !fn_inflate || !fn_end) {
		say("noblelte-autorun: dlsym libz failed\n");
		dlclose(zl);
		return 0;
	}
	FILE *fp = fopen(ipa, "rb");
	if (!fp) {
		dlclose(zl);
		return 0;
	}
	off_t fsz = st.st_size;
	size_t tail = (size_t)(fsz > 65557 ? 65557 : fsz);
	uint8_t *tbuf = malloc(tail);
	if (!tbuf) {
		fclose(fp);
		dlclose(zl);
		return 0;
	}
	fseeko(fp, fsz - (off_t)tail, SEEK_SET);
	if (fread(tbuf, 1, tail, fp) != tail) {
		free(tbuf);
		fclose(fp);
		dlclose(zl);
		return 0;
	}
	ssize_t eocd = -1;
	for (ssize_t i = (ssize_t)tail - 22; i >= 0; i--) {
		if (rd32(tbuf + i) == 0x06054b50u) {
			eocd = i;
			break;
		}
	}
	if (eocd < 0) {
		say("noblelte-autorun: wa.ipa missing ZIP EOCD\n");
		free(tbuf);
		fclose(fp);
		dlclose(zl);
		return 0;
	}
	uint16_t nent = rd16(tbuf + eocd + 10);
	uint32_t cd_sz = rd32(tbuf + eocd + 12);
	uint32_t cd_off = rd32(tbuf + eocd + 16);
	free(tbuf);

	uint8_t *cd = malloc(cd_sz);
	if (!cd) {
		fclose(fp);
		dlclose(zl);
		return 0;
	}
	fseeko(fp, (off_t)cd_off, SEEK_SET);
	if (fread(cd, 1, cd_sz, fp) != cd_sz) {
		free(cd);
		fclose(fp);
		dlclose(zl);
		return 0;
	}

	uint8_t *inbuf = malloc(65536);
	uint8_t *outbuf = malloc(65536);
	if (!inbuf || !outbuf) {
		free(inbuf);
		free(outbuf);
		free(cd);
		fclose(fp);
		dlclose(zl);
		return 0;
	}

	say("noblelte-autorun: installing wa.ipa (%u entries, %lld B)\n", nent, (long long)fsz);
	size_t pos = 0;
	unsigned extracted = 0, failed = 0;
	for (uint16_t e = 0; e < nent && pos + 46 <= cd_sz; e++) {
		if (rd32(cd + pos) != 0x02014b50u) {
			break;
		}
		uint16_t method = rd16(cd + pos + 10);
		uint32_t csize = rd32(cd + pos + 20);
		uint16_t nlen = rd16(cd + pos + 28);
		uint16_t xlen = rd16(cd + pos + 30);
		uint16_t clen = rd16(cd + pos + 32);
		uint32_t lhoff = rd32(cd + pos + 42);
		const char *name = (const char *)(cd + pos + 46);
		pos += 46u + nlen + xlen + clen;

		if (nlen <= 8 || nlen >= 800 || memcmp(name, "Payload/", 8) != 0 || name[nlen - 1] == '/') {
			continue;
		}
		char dst[1024];
		snprintf(dst, sizeof(dst), "/Applications/%.*s", (int)(nlen - 8), name + 8);
		char *slash = strrchr(dst, '/');
		if (slash) {
			*slash = '\0';
			mkdir_p(dst);
			*slash = '/';
		}
		uint8_t lh[30];
		fseeko(fp, (off_t)lhoff, SEEK_SET);
		if (fread(lh, 1, 30, fp) != 30 || rd32(lh) != 0x04034b50u) {
			failed++;
			continue;
		}
		fseeko(fp, (off_t)(lhoff + 30u + rd16(lh + 26) + rd16(lh + 28)), SEEK_SET);
		int ofd = open(dst, O_WRONLY | O_CREAT | O_TRUNC, 0644);
		if (ofd < 0) {
			failed++;
			continue;
		}
		uint32_t first4 = 0;
		bool got_magic = false;
		bool ok = true;
		if (method == 0) {
			uint32_t rem = csize;
			while (rem > 0) {
				size_t chunk = rem > 65536u ? 65536u : rem;
				if (fread(inbuf, 1, chunk, fp) != chunk || write(ofd, inbuf, chunk) != (ssize_t)chunk) {
					ok = false;
					break;
				}
				if (!got_magic && chunk >= 4) {
					first4 = rd32(inbuf);
					got_magic = true;
				}
				rem -= (uint32_t)chunk;
			}
		} else if (method == 8) {
			z_stream zs;
			memset(&zs, 0, sizeof(zs));
			if (fn_init2(&zs, -MAX_WBITS, ZLIB_VERSION, (int)sizeof(z_stream)) != Z_OK) {
				ok = false;
			} else {
				uint32_t rem = csize;
				int zrc = Z_OK;
				while (zrc != Z_STREAM_END && ok) {
					if (zs.avail_in == 0 && rem > 0) {
						size_t chunk = rem > 65536u ? 65536u : rem;
						if (fread(inbuf, 1, chunk, fp) != chunk) {
							ok = false;
							break;
						}
						zs.next_in = inbuf;
						zs.avail_in = (uInt)chunk;
						rem -= (uint32_t)chunk;
					}
					zs.next_out = outbuf;
					zs.avail_out = 65536u;
					zrc = fn_inflate(&zs, Z_NO_FLUSH);
					if (zrc != Z_OK && zrc != Z_STREAM_END) {
						ok = false;
						break;
					}
					size_t have = 65536u - zs.avail_out;
					if (have > 0) {
						if (!got_magic && have >= 4) {
							first4 = rd32(outbuf);
							got_magic = true;
						}
						if (write(ofd, outbuf, have) != (ssize_t)have) {
							ok = false;
							break;
						}
					}
				}
				fn_end(&zs);
			}
		} else {
			ok = false;
		}
		if (ok && got_magic &&
		    (first4 == 0xfeedfacfu || first4 == 0xfeedfaceu || first4 == 0xcafebabeu || first4 == 0xbebafecau)) {
			(void)fchmod(ofd, 0755);
		}
		close(ofd);
		if (ok) {
			extracted++;
		} else {
			failed++;
		}
	}

	free(inbuf);
	free(outbuf);
	free(cd);
	fclose(fp);
	dlclose(zl);

	/* Clear LaunchServices cache so SpringBoard picks up /Applications/WhatsApp.app */
	DIR *d = opendir("/private/var/mobile/Library/Caches");
	if (d) {
		struct dirent *de;
		while ((de = readdir(d)) != NULL) {
			if (strstr(de->d_name, "LaunchServices") != NULL && strstr(de->d_name, ".csstore") != NULL) {
				char p[512];
				snprintf(p, sizeof(p), "/private/var/mobile/Library/Caches/%s", de->d_name);
				(void)unlink(p);
			}
		}
		closedir(d);
	}
	if (extracted > 0 && failed == 0) {
		(void)unlink(ipa);
	}
	say("noblelte-autorun: wa.ipa extracted=%u failed=%u\n", extracted, failed);
	return extracted > 0 ? 1 : 0;
}

static void
cf_set_int(CFMutableDictionaryRef d, CFStringRef k, int v)
{
	CFNumberRef n = CFNumberCreate(kCFAllocatorDefault, kCFNumberIntType, &v);
	if (n) {
		CFDictionarySetValue(d, k, n);
		CFRelease(n);
	}
}

static void
mkdir_mobile_tree(const char *base)
{
	char sub[512];
	const char *subs[] = { "", "/Documents", "/Library", "/Library/Caches", "/Library/Preferences", "/tmp" };
	for (size_t i = 0; i < sizeof(subs) / sizeof(subs[0]); i++) {
		snprintf(sub, sizeof(sub), "%s%s", base, subs[i]);
		mkdir_p(sub);
		(void)chown(sub, 501, 501);
		(void)chmod(sub, 0755);
	}
}

static void
write_mcm_metadata(const char *dir, const char *ident, int mcm_class)
{
	char p[512];
	snprintf(p, sizeof(p), "%s/.com.apple.mobile_container_manager.metadata.plist", dir);
	struct stat st;
	if (stat(p, &st) == 0 && st.st_size > 0) {
		return;
	}
	CFMutableDictionaryRef m = CFDictionaryCreateMutable(kCFAllocatorDefault, 4,
	    &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
	if (!m) {
		return;
	}
	CFStringRef cfid = CFStringCreateWithCString(kCFAllocatorDefault, ident, kCFStringEncodingUTF8);
	if (cfid) {
		CFDictionarySetValue(m, CFSTR("MCMMetadataIdentifier"), cfid);
		CFRelease(cfid);
	}
	cf_set_int(m, CFSTR("MCMMetadataContentClass"), mcm_class);
	cf_set_int(m, CFSTR("MCMMetadataSchemaVersion"), 2);
	CFDataRef data = CFPropertyListCreateData(kCFAllocatorDefault, m,
	    kCFPropertyListBinaryFormat_v1_0, 0, NULL);
	CFRelease(m);
	if (!data) {
		return;
	}
	int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (fd >= 0) {
		(void)write(fd, CFDataGetBytePtr(data), (size_t)CFDataGetLength(data));
		close(fd);
		(void)chown(p, 501, 501);
	}
	CFRelease(data);
}

static void
register_whatsapp(void)
{
	if (access("/Applications/WhatsApp.app/WhatsApp", F_OK) != 0) {
		return;
	}
	/* Ensure BulletinBoard & UserNotifications dirs are writable by mobile so Allow Notifications persists */
	const char *notif_dirs[] = {
		"/private/var/mobile/Library/BulletinBoard",
		"/private/var/mobile/Library/UserNotifications",
		"/private/var/mobile/Library/UserNotifications/Remote",
	};
	for (size_t i = 0; i < sizeof(notif_dirs) / sizeof(notif_dirs[0]); i++) {
		mkdir_p(notif_dirs[i]);
		(void)chown(notif_dirs[i], 501, 501);
		(void)chmod(notif_dirs[i], 0755);
	}
	/* Only register once as User so future boots don't reset notification/TCC permissions */
	if (access("/private/var/herolte/wa_user_v78.done", F_OK) == 0) {
		say("noblelte-autorun: WhatsApp already registered as User (v7.8), skipping\n");
		return;
	}
	void *objc = dlopen("/usr/lib/libobjc.A.dylib", RTLD_LAZY);
	void *cs = dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices", RTLD_LAZY);
	void *fnd = dlopen("/System/Library/Frameworks/Foundation.framework/Foundation", RTLD_LAZY);
	void *mcm = dlopen("/System/Library/PrivateFrameworks/MobileContainerManager.framework/MobileContainerManager", RTLD_LAZY);
	if (!objc || !cs || !fnd) {
		say("noblelte-autorun: dlopen frameworks failed\n");
		return;
	}
	void *(*get_cls)(const char *) = dlsym(objc, "objc_getClass");
	void *(*reg_sel)(const char *) = dlsym(objc, "sel_registerName");
	void *msg = dlsym(objc, "objc_msgSend");
	if (!get_cls || !reg_sel || !msg) {
		return;
	}
	void *(*send0)(void *, void *) = (void *(*)(void *, void *))msg;
	int (*send1_bool)(void *, void *, void *) = (int (*)(void *, void *, void *))msg;
	void *(*send4_mcm)(void *, void *, void *, int, void *, void *) =
	    (void *(*)(void *, void *, void *, int, void *, void *))msg;

	CFStringRef bid = CFSTR("net.whatsapp.WhatsAppSMB");
	CFStringRef cpath = NULL;
	if (mcm) {
		void *mcm_cls = get_cls("MCMAppDataContainer");
		if (mcm_cls) {
			void *cont = send4_mcm(mcm_cls,
			    reg_sel("containerWithIdentifier:createIfNecessary:existed:error:"),
			    (void *)bid, 1, NULL, NULL);
			if (cont) {
				void *curl = send0(cont, reg_sel("url"));
				if (curl) {
					cpath = (CFStringRef)send0(curl, reg_sel("path"));
				}
			}
		}
	}
	const char *fb = "/private/var/mobile/Containers/Data/Application/A1B2C3D4-E5F6-4789-ABCD-0123456789AB";
	if (!cpath) {
		mkdir_mobile_tree(fb);
		write_mcm_metadata(fb, "net.whatsapp.WhatsAppSMB", 2);
		cpath = CFSTR("/private/var/mobile/Containers/Data/Application/A1B2C3D4-E5F6-4789-ABCD-0123456789AB");
	} else {
		char cbuf[512];
		if (CFStringGetCString(cpath, cbuf, sizeof(cbuf), kCFStringEncodingUTF8)) {
			mkdir_mobile_tree(cbuf);
		}
	}

	/* Create & register all 5 WhatsApp Business App Group containers */
	static const struct { const char *gid; const char *uuid; } groups[] = {
		{ "group.net.whatsapp.WhatsApp.shared",     "11111111-2222-3333-4444-555555555501" },
		{ "group.net.whatsapp.WhatsAppSMB.shared",  "11111111-2222-3333-4444-555555555502" },
		{ "group.net.whatsapp.WhatsAppSMB.private", "11111111-2222-3333-4444-555555555503" },
		{ "group.net.whatsapp.family",              "11111111-2222-3333-4444-555555555504" },
		{ "group.com.facebook.family",              "11111111-2222-3333-4444-555555555505" },
	};
	CFMutableDictionaryRef grp_dict = CFDictionaryCreateMutable(kCFAllocatorDefault, 8,
	    &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
	CFMutableArrayRef grp_arr = CFArrayCreateMutable(kCFAllocatorDefault, 8, &kCFTypeArrayCallBacks);
	void *mcm_grp_cls = mcm ? get_cls("MCMSharedDataContainer") : NULL;
	for (size_t i = 0; i < sizeof(groups) / sizeof(groups[0]); i++) {
		CFStringRef cfgid = CFStringCreateWithCString(kCFAllocatorDefault, groups[i].gid, kCFStringEncodingUTF8);
		if (!cfgid) {
			continue;
		}
		CFArrayAppendValue(grp_arr, cfgid);
		CFStringRef gpath = NULL;
		if (mcm_grp_cls) {
			void *gcont = send4_mcm(mcm_grp_cls,
			    reg_sel("containerWithIdentifier:createIfNecessary:existed:error:"),
			    (void *)cfgid, 1, NULL, NULL);
			if (gcont) {
				void *gurl = send0(gcont, reg_sel("url"));
				if (gurl) {
					gpath = (CFStringRef)send0(gurl, reg_sel("path"));
				}
			}
		}
		if (gpath) {
			char gbuf[512];
			if (CFStringGetCString(gpath, gbuf, sizeof(gbuf), kCFStringEncodingUTF8)) {
				mkdir_mobile_tree(gbuf);
			}
			CFDictionarySetValue(grp_dict, cfgid, gpath);
		} else {
			char gbuf[512];
			snprintf(gbuf, sizeof(gbuf), "/private/var/mobile/Containers/Shared/AppGroup/%s", groups[i].uuid);
			mkdir_mobile_tree(gbuf);
			write_mcm_metadata(gbuf, groups[i].gid, 7);
			CFStringRef cfgp = CFStringCreateWithCString(kCFAllocatorDefault, gbuf, kCFStringEncodingUTF8);
			if (cfgp) {
				CFDictionarySetValue(grp_dict, cfgid, cfgp);
				CFRelease(cfgp);
			}
		}
		CFRelease(cfgid);
	}

	CFMutableDictionaryRef ent_dict = CFDictionaryCreateMutable(kCFAllocatorDefault, 4,
	    &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
	if (ent_dict) {
		CFDictionarySetValue(ent_dict, CFSTR("application-identifier"), CFSTR("57T9237FN3.net.whatsapp.WhatsAppSMB"));
		CFDictionarySetValue(ent_dict, CFSTR("com.apple.developer.team-identifier"), CFSTR("57T9237FN3"));
		CFDictionarySetValue(ent_dict, CFSTR("com.apple.security.application-groups"), grp_arr);
	}

	CFMutableDictionaryRef dict = CFDictionaryCreateMutable(kCFAllocatorDefault, 28,
	    &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
	CFMutableDictionaryRef env = CFDictionaryCreateMutable(kCFAllocatorDefault, 4,
	    &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
	CFMutableDictionaryRef plugins = CFDictionaryCreateMutable(kCFAllocatorDefault, 0,
	    &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
	if (!dict || !env || !plugins) {
		return;
	}
	CFStringRef tmpdir = CFStringCreateWithFormat(kCFAllocatorDefault, NULL, CFSTR("%@/tmp"), cpath);
	CFDictionarySetValue(env, CFSTR("CFFIXED_USER_HOME"), cpath);
	CFDictionarySetValue(env, CFSTR("HOME"), cpath);
	if (tmpdir) {
		CFDictionarySetValue(env, CFSTR("TMPDIR"), tmpdir);
		CFRelease(tmpdir);
	}

	CFDictionarySetValue(dict, CFSTR("ApplicationType"), CFSTR("User"));
	CFDictionarySetValue(dict, CFSTR("CFBundleIdentifier"), bid);
	CFDictionarySetValue(dict, CFSTR("CodeInfoIdentifier"), bid);
	cf_set_int(dict, CFSTR("CompatibilityState"), 0);
	CFDictionarySetValue(dict, CFSTR("IsContainerized"), kCFBooleanTrue);
	CFDictionarySetValue(dict, CFSTR("Container"), cpath);
	if (grp_dict) {
		CFDictionarySetValue(dict, CFSTR("GroupContainers"), grp_dict);
	}
	if (ent_dict) {
		CFDictionarySetValue(dict, CFSTR("Entitlements"), ent_dict);
	}
	CFDictionarySetValue(dict, CFSTR("EnvironmentVariables"), env);
	CFDictionarySetValue(dict, CFSTR("IsDeletable"), kCFBooleanTrue);
	CFDictionarySetValue(dict, CFSTR("Path"), CFSTR("/Applications/WhatsApp.app"));
	CFDictionarySetValue(dict, CFSTR("SignerOrganization"), CFSTR("Apple Inc."));
	cf_set_int(dict, CFSTR("SignatureVersion"), 132352);
	CFDictionarySetValue(dict, CFSTR("SignerIdentity"), CFSTR("Apple iPhone OS Application Signing"));
	CFDictionarySetValue(dict, CFSTR("IsAdHocSigned"), kCFBooleanTrue);
	cf_set_int(dict, CFSTR("LSInstallType"), 1);
	cf_set_int(dict, CFSTR("HasMIDBasedSINF"), 0);
	cf_set_int(dict, CFSTR("MissingSINF"), 0);
	cf_set_int(dict, CFSTR("FamilyID"), 0);
	cf_set_int(dict, CFSTR("IsOnDemandInstallCapable"), 0);
	CFDictionarySetValue(dict, CFSTR("_LSBundlePlugins"), plugins);

	void *ws_cls = get_cls("LSApplicationWorkspace");
	int ok = 0;
	if (ws_cls) {
		void *ws = send0(ws_cls, reg_sel("defaultWorkspace"));
		if (ws) {
			for (int tries = 0; tries < 4 && !ok; tries++) {
				if (tries > 0) {
					sleep(2);
				}
				ok = send1_bool(ws, reg_sel("registerApplicationDictionary:"), (void *)dict);
			}
		}
	}
	say("noblelte-autorun: registerApplicationDictionary(/Applications/WhatsApp.app, type=User, groups=5) = %d\n", ok);
	if (ent_dict) CFRelease(ent_dict);
	if (grp_arr) CFRelease(grp_arr);
	if (grp_dict) CFRelease(grp_dict);
	CFRelease(plugins);
	CFRelease(env);
	CFRelease(dict);
	if (ok) {
		int mfd = open("/private/var/herolte/wa_user_v78.done", O_WRONLY | O_CREAT | O_TRUNC, 0644);
		if (mfd >= 0) {
			(void)write(mfd, "1\n", 2);
			close(mfd);
		}
		sleep(1);
		restart_proc("SpringBoard");
	}
}

static void
restart_proc(const char *target)
{
	int pids[512];
	int nbytes = proc_listallpids(pids, (int)sizeof(pids));
	int count = nbytes > 0 ? nbytes / (int)sizeof(int) : 0;
	for (int i = 0; i < count && i < 512; i++) {
		char name[64];
		memset(name, 0, sizeof(name));
		if (pids[i] > 1 && proc_name(pids[i], name, (uint32_t)sizeof(name)) > 0 &&
		    strcmp(name, target) == 0) {
			(void)kill(pids[i], SIGTERM);
			say("noblelte-autorun: restarted %s pid=%d\n", target, pids[i]);
		}
	}
}

static void
init_bluetooth(void)
{
	const char *hcd_path = DROP_DIR "bt/bt.hcd";
	struct stat st;
	if (stat(hcd_path, &st) != 0 || st.st_size < 16 || st.st_size > 262144) {
		say("noblelte-autorun: no BT patch at %s\n", hcd_path);
		return;
	}
	int fd = open(hcd_path, O_RDONLY);
	if (fd < 0) {
		say("noblelte-autorun: open %s failed errno=%d\n", hcd_path, errno);
		return;
	}
	void *buf = malloc((size_t)st.st_size);
	if (!buf) {
		close(fd);
		return;
	}
	ssize_t n = read(fd, buf, (size_t)st.st_size);
	close(fd);
	if (n != (ssize_t)st.st_size) {
		free(buf);
		say("noblelte-autorun: short read on %s\n", hcd_path);
		return;
	}
	int rc_fw = sysctlbyname("kern.notefe_bt_fw", NULL, NULL, buf, (size_t)n);
	free(buf);
	int level = 8;
	int rc_bt = sysctlbyname("kern.notefe_bt", NULL, NULL, &level, sizeof(level));
	say("noblelte-autorun: BT fw=%d bt=8 -> %d (errno=%d)\n", rc_fw, rc_bt, rc_bt ? errno : 0);
	if (rc_bt == 0) {
		sleep(1);
		restart_proc("bluetoothd");
	}
}

int
main(void)
{
	say("noblelte-autorun: starting (v7.6)\n");
	int hal_changed = 0;
	hal_changed |= disable_bt_audio();
	disable_heat_daemons();
	hal_changed |= install_audio_plugin();
	write_disabled_jobs();
	configure_ui_and_autolock();
	restart_proc("coreduetd");
	restart_proc("biomed");
	restart_proc("dasd");
	restart_proc("chronod");
	restart_proc("identityservicesd");
	int ipa_installed = install_ipa();
	init_bluetooth();
	register_whatsapp();
	if (hal_changed) {
		sleep(2);
		restart_proc("mediaserverd");
	}
	if (ipa_installed) {
		sleep(2);
		restart_proc("lsd");
		sleep(1);
		restart_proc("SpringBoard");
	}
	say("noblelte-autorun: done (v7.5 hal_changed=%d ipa=%d)\n", hal_changed, ipa_installed);
	return 0;
}
