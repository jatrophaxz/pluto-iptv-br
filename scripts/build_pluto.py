
#!/usr/bin/env python3

import concurrent.futures
import subprocess
import sys
import time
from pathlib import Path

SOURCE = (
    "https://raw.githubusercontent.com/"
    "iptv-org/iptv/master/streams/br_pluto.m3u"
)

OUT = Path("playlist/pluto_filtrada.m3u")

WORKERS = 20
TIMEOUT = 12
USER_AGENT = (
    "AppleCoreMedia/1.0.0 "
    "(Apple TV; U; CPU OS 16_0 like Mac OS X)"
)


def download_playlist():
    result = subprocess.run(
        ["curl", "-fLsS", "--max-time", "60", SOURCE],
        capture_output=True,
        text=True,
        check=True
    )

    lines = result.stdout.splitlines()

    if not lines or not lines[0].startswith("#EXTM3U"):
        raise RuntimeError("Playlist original inválida")

    return lines


def parse_channels(lines):
    header = lines[0]
    channels = []
    block = []

    for line in lines[1:]:
        if line.startswith("#EXTINF"):
            block = [line]
        elif line.startswith("#"):
            if block:
                block.append(line)
        elif line.strip():
            if block:
                channels.append((block, line.strip()))
            block = []

    return header, channels


def is_alive(url):
    cmd = [
        "curl", "-sL",
        "--connect-timeout", "5",
        "-m", str(TIMEOUT),
        "--max-filesize", "400000",
        "-A", USER_AGENT,
        "-w", "\n@@%{http_code}",
        url
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=TIMEOUT + 5
        )
    except subprocess.SubprocessError:
        return False

    body, _, code = result.stdout.rpartition("\n@@")

    return (
        code.strip() == "200"
        and "#EXTM3U" in body[:500]
    )


def main():
    lines = download_playlist()
    header, channels = parse_channels(lines)

    print(f"Encontrados: {len(channels)} canais", flush=True)

    if len(channels) < 20:
        raise RuntimeError("Playlist original suspeita")

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=WORKERS
    ) as pool:
        results = list(
            pool.map(lambda item: is_alive(item[1]), channels)
        )

    approved = [
        channel
        for channel, alive in zip(channels, results)
        if alive
    ]

    print(f"Funcionando: {len(approved)}/{len(channels)}")

    minimum = max(20, int(len(channels) * 0.30))

    if len(approved) < minimum:
        raise RuntimeError(
            f"Poucos canais aprovados ({len(approved)}). "
            "Mantendo playlist anterior."
        )

    output = [header]

    for metadata, url in approved:
        output.extend(metadata)
        output.append(url)

    OUT.parent.mkdir(parents=True, exist_ok=True)

    temp = OUT.with_suffix(".tmp")
    temp.write_text(
        "\n".join(output) + "\n",
        encoding="utf-8"
    )
    temp.replace(OUT)

    print(f"Playlist salva: {OUT}")
    print(f"Total final: {len(approved)}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERRO: {error}", file=sys.stderr)
        sys.exit(1)
