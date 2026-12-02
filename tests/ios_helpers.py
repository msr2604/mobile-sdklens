"""Builds tiny synthetic iOS apps for the tests: Mach-O binaries with the load commands and
sections sdklens reads, property lists, privacy manifests, .app folders and .ipa files.
Nothing here is a real app or real SDK code; every binary is a few hundred bytes."""

from __future__ import annotations

import plistlib
import struct
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

MH_MAGIC = 0xFEEDFACE
MH_MAGIC_64 = 0xFEEDFACF
CPU_ARM64 = 0x0100000C
CPU_ARM = 12
CPU_X86_64 = 0x01000007
LC_SEGMENT = 0x1
LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x2
LC_LOAD_DYLIB = 0xC
LC_LOAD_WEAK_DYLIB = 0x80000018
LC_CODE_SIGNATURE = 0x1D
LC_ENCRYPTION_INFO = 0x21
LC_ENCRYPTION_INFO_64 = 0x2C
LC_BUILD_VERSION = 0x32
PLATFORM_IOS = 2
PLATFORM_IOS_SIMULATOR = 7


def _pad8(data: bytes) -> bytes:
    return data + b"\0" * (-len(data) % 8)


def signature(entitlements: dict[str, Any] | None) -> bytes:
    """A code signature SuperBlob holding an entitlements blob (and a dummy code directory)."""
    blobs: list[tuple[int, bytes]] = [(0, struct.pack(">II", 0xFADE0C02, 8))]
    if entitlements is not None:
        xml = plistlib.dumps(entitlements)
        blobs.append((5, struct.pack(">II", 0xFADE7171, 8 + len(xml)) + xml))
    offset = 12 + 8 * len(blobs)
    index, body = b"", b""
    for slot, blob in blobs:
        index += struct.pack(">II", slot, offset + len(body))
        body += blob
    return struct.pack(">III", 0xFADE0CC0, offset + len(body), len(blobs)) + index + body


def macho(
    classnames: Sequence[str] = (),
    dylibs: Sequence[str] = (),
    weak: Sequence[str] = (),
    imports: Sequence[str] = (),
    encrypted: bool = False,
    entitlements: dict[str, Any] | None = None,
    signed: bool = True,
    platform: int = PLATFORM_IOS,
    cpu: int = CPU_ARM64,
    bits: int = 64,
) -> bytes:
    """A thin Mach-O: a __TEXT segment with an __objc_classname section, the given linked
    libraries, an encryption info command (cryptid 1 when `encrypted`, and the class names
    replaced by noise, as FairPlay leaves them), a build version, a symbol table importing
    `imports`, and a code signature with `entitlements`."""
    is64 = bits == 64
    header_size = 32 if is64 else 28
    seg_size = (72 + 80) if is64 else (56 + 68)
    names = b"".join(n.encode() + b"\0" for n in classnames)
    if encrypted:
        names = bytes((i * 37 + 11) % 251 + 1 for i in range(len(names)))
    lib_cmds = b""
    for lib, cmd in [(d, LC_LOAD_DYLIB) for d in dylibs] + [(w, LC_LOAD_WEAK_DYLIB) for w in weak]:
        name = _pad8(lib.encode() + b"\0")
        lib_cmds += struct.pack("<IIIIII", cmd, 24 + len(name), 24, 2, 0x10000, 0x10000) + name
    enc_size = 24 if is64 else 20
    sym_strings = b"\0" + b"".join(s.encode() + b"\0" for s in imports)
    nlist = 16 if is64 else 12
    sig = signature(entitlements) if signed else b""
    sizeofcmds = seg_size + len(lib_cmds) + enc_size + 24 + 24 + (16 if signed else 0)
    ncmds = 1 + len(dylibs) + len(weak) + 1 + 1 + 1 + (1 if signed else 0)
    names_off = header_size + sizeofcmds
    symoff = names_off + len(names)
    stroff = symoff + nlist * len(imports)
    sigoff = stroff + len(sym_strings)

    magic = MH_MAGIC_64 if is64 else MH_MAGIC
    out = struct.pack("<IiiIIII", magic, cpu, 0, 2, ncmds, sizeofcmds, 0)
    if is64:
        out += b"\0\0\0\0"
        out += struct.pack("<II16sQQQQiiII", LC_SEGMENT_64, seg_size, b"__TEXT", 0,
                           len(names), names_off, len(names), 5, 5, 1, 0)  # fmt: skip
        out += struct.pack("<16s16sQQIIIIIIII", b"__objc_classname", b"__TEXT", 0, len(names),
                           names_off, 0, 0, 0, 2, 0, 0, 0)  # fmt: skip
    else:
        out += struct.pack("<II16sIIIIiiII", LC_SEGMENT, seg_size, b"__TEXT", 0,
                           len(names), names_off, len(names), 5, 5, 1, 0)  # fmt: skip
        out += struct.pack("<16s16sIIIIIIIII", b"__objc_classname", b"__TEXT", 0, len(names),
                           names_off, 0, 0, 0, 2, 0, 0)  # fmt: skip
    out += lib_cmds
    if is64:
        out += struct.pack("<IIIIII", LC_ENCRYPTION_INFO_64, 24, names_off, len(names),
                           int(encrypted), 0)  # fmt: skip
    else:
        out += struct.pack("<IIIII", LC_ENCRYPTION_INFO, 20, names_off, len(names),
                           int(encrypted))  # fmt: skip
    out += struct.pack("<IIIIII", LC_BUILD_VERSION, 24, platform, 17 << 16, 18 << 16, 0)
    out += struct.pack("<IIIIII", LC_SYMTAB, 24, symoff, len(imports), stroff, len(sym_strings))
    if signed:
        out += struct.pack("<IIII", LC_CODE_SIGNATURE, 16, sigoff, len(sig))
    assert len(out) == names_off
    out += names
    strx = 1
    for s in imports:
        if is64:
            out += struct.pack("<IBBHQ", strx, 0x01, 0, 0, 0)
        else:
            out += struct.pack("<IBBHI", strx, 0x01, 0, 0, 0)
        strx += len(s.encode()) + 1
    return out + sym_strings + sig


def fat(*slices: tuple[int, bytes]) -> bytes:
    """A universal binary holding (cpu type, thin slice) pairs."""
    header = struct.pack(">II", 0xCAFEBABE, len(slices))
    offset = 4096
    entries, body = b"", b""
    for cpu, data in slices:
        entries += struct.pack(">iiIII", cpu, 0, offset + len(body), len(data), 12)
        body += data
        body += b"\0" * (-len(body) % 16)
    return (header + entries).ljust(offset, b"\0") + body


def plist(value: dict[str, Any], binary: bool = True) -> bytes:
    return plistlib.dumps(value, fmt=plistlib.FMT_BINARY if binary else plistlib.FMT_XML)


def info(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "CFBundleIdentifier": "com.example.app",
        "CFBundleName": "Example",
        "CFBundleExecutable": "Example",
        "CFBundleShortVersionString": "2.1.0",
        "CFBundleVersion": "210",
        "DTSDKName": "iphoneos18.0",
        "MinimumOSVersion": "15.0",
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def framework_info(bundle_id: str, version: str, name: str) -> bytes:
    return plist(
        {
            "CFBundleIdentifier": bundle_id,
            "CFBundleShortVersionString": version,
            "CFBundleExecutable": name,
            "CFBundlePackageType": "FMWK",
        }
    )


def privacy(
    tracking: bool = False,
    domains: Sequence[str] = (),
    collected: Sequence[tuple[str, bool, bool, Sequence[str]]] = (),
    apis: Sequence[tuple[str, Sequence[str]]] = (),
) -> bytes:
    """A PrivacyInfo.xcprivacy. `collected` items: (data type suffix, linked, tracking,
    purpose suffixes); `apis` items: (category suffix, reasons)."""
    return plist(
        {
            "NSPrivacyTracking": tracking,
            "NSPrivacyTrackingDomains": list(domains),
            "NSPrivacyCollectedDataTypes": [
                {
                    "NSPrivacyCollectedDataType": "NSPrivacyCollectedDataType" + kind,
                    "NSPrivacyCollectedDataTypeLinked": linked,
                    "NSPrivacyCollectedDataTypeTracking": tracks,
                    "NSPrivacyCollectedDataTypePurposes": [
                        "NSPrivacyCollectedDataTypePurpose" + p for p in purposes
                    ],
                }
                for kind, linked, tracks, purposes in collected
            ],
            "NSPrivacyAccessedAPITypes": [
                {
                    "NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategory" + kind,
                    "NSPrivacyAccessedAPITypeReasons": list(reasons),
                }
                for kind, reasons in apis
            ],
        },
        binary=False,
    )


def write_app(root: Path, files: dict[str, bytes]) -> Path:
    for name, data in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    return root


def write_ipa(path: Path, files: dict[str, bytes], app_name: str = "Example.app") -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(f"Payload/{app_name}/{name}", data, zipfile.ZIP_DEFLATED)
    return path


# --- a realistic app ------------------------------------------------------------------------

FB = "Frameworks/FBSDKCoreKit.framework"


def kids_game(encrypted: bool = False) -> dict[str, bytes]:
    """A game with three SDKs, each seen a different way:

    - a dynamic framework (a fake FBSDKCoreKit.framework with its Info.plist and privacy
      manifest, linked from the main binary);
    - a static SDK merged into the main binary (Google Mobile Ads-like class names, with its
      resource bundle and that bundle's privacy manifest);
    - a framework the registry does not know (Lottie-like), and the app's own framework.

    It links Apple's DeclaredAgeRange framework and has the Declared Age Range entitlement.
    `encrypted` makes the app's and the framework's binaries encrypted, as App Store downloads
    are."""
    main = macho(
        classnames=[
            "AppDelegate",
            "SceneDelegate",
            "GADBannerView",
            "GADMobileAds",
            "GADRequest",
            "GADInterstitialAd",
            "_TtC8KidsGame14GameController",
            "_TtC8KidsGame9LevelView",
        ],
        dylibs=[
            "@rpath/FBSDKCoreKit.framework/FBSDKCoreKit",
            "@rpath/Lottie.framework/Lottie",
            "@rpath/KidsKit.framework/KidsKit",
            "/System/Library/Frameworks/UIKit.framework/UIKit",
            "/System/Library/Frameworks/DeclaredAgeRange.framework/DeclaredAgeRange",
            "/usr/lib/libobjc.A.dylib",
        ],
        weak=[
            "/System/Library/Frameworks/AppTrackingTransparency.framework/AppTrackingTransparency"
        ],
        imports=[
            "_OBJC_CLASS_$_FBSDKApplicationDelegate",
            "_OBJC_CLASS_$_FBSDKSettings",
            "_OBJC_CLASS_$_UIViewController",
            "_objc_msgSend",
            "_NSUserDefaults",
        ],
        encrypted=encrypted,
        entitlements={
            "application-identifier": "ABCDE12345.com.example.kidsgame",
            "com.apple.developer.declared-age-range": True,
            "get-task-allow": False,
        },
    )
    fb_binary = macho(
        classnames=[
            "FBSDKAppEvents",
            "FBSDKSettings",
            "FBSDKApplicationDelegate",
            "_TtC12FBSDKCoreKit16AppEventsUtility",
        ],  # fmt: skip
        dylibs=["/System/Library/Frameworks/Foundation.framework/Foundation"],
        encrypted=encrypted,
    )
    return {
        "Info.plist": plist(
            info(
                CFBundleIdentifier="com.example.kidsgame",
                CFBundleName="KidsGame",
                CFBundleExecutable="KidsGame",
                NSCameraUsageDescription="Take a photo for your avatar.",
                NSLocationWhenInUseUsageDescription="Find games near you.",
                NSUserTrackingUsageDescription="Show ads that fit you.",
                GADApplicationIdentifier="ca-app-pub-0000000000000000~0000000000",
                FacebookAutoLogAppEventsEnabled=False,
            )
        ),
        "KidsGame": main,
        "PrivacyInfo.xcprivacy": privacy(
            apis=[("UserDefaults", ["CA92.1"])],
            collected=[("GameplayContent", False, False, ["AppFunctionality"])],
        ),
        f"{FB}/FBSDKCoreKit": fb_binary,
        f"{FB}/Info.plist": framework_info(
            "com.facebook.sdk.FBSDKCoreKit", "17.0.0", "FBSDKCoreKit"
        ),
        f"{FB}/PrivacyInfo.xcprivacy": privacy(
            tracking=True,
            domains=["tracking.example.net"],
            collected=[
                ("DeviceID", True, True, ["ThirdPartyAdvertising", "Analytics"]),
                ("ProductInteraction", True, True, ["Analytics"]),
                ("AdvertisingData", True, True, ["ThirdPartyAdvertising"]),
            ],
            apis=[("UserDefaults", ["CA92.1"])],
        ),
        "GoogleMobileAdsResources.bundle/PrivacyInfo.xcprivacy": privacy(
            tracking=True,
            domains=["ads.example.org"],
            collected=[
                ("DeviceID", False, True, ["ThirdPartyAdvertising"]),
                ("CrashData", False, False, ["AppFunctionality"]),
                ("CoarseLocation", False, False, ["ThirdPartyAdvertising"]),
            ],
            apis=[("SystemBootTime", ["35F9.1"])],
        ),
        "GoogleMobileAdsResources.bundle/Info.plist": plist({"CFBundleIdentifier": "x"}),
        "Frameworks/Lottie.framework/Lottie": macho(classnames=["_TtC6Lottie13AnimationView"]),
        "Frameworks/Lottie.framework/Info.plist": framework_info(
            "com.airbnb.Lottie", "4.4.0", "Lottie"
        ),
        "Frameworks/KidsKit.framework/KidsKit": macho(classnames=["_TtC7KidsKit5Store"]),
        "Frameworks/KidsKit.framework/Info.plist": framework_info(
            "com.example.KidsKit", "1.0", "KidsKit"
        ),
        "PlugIns/Widget.appex/Info.plist": plist(
            info(CFBundleIdentifier="com.example.kidsgame.widget", CFBundleExecutable="Widget")
        ),
        "PlugIns/Widget.appex/Widget": macho(classnames=["_TtC6Widget8Provider"]),
        "Settings.bundle/Root.plist": plist({"PreferenceSpecifiers": []}),
        "Assets.car": b"\0" * 16,
    }
