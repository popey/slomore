# slomore

slower `more`: `slomore`

A custom pager that outputs lines with a delay, allowing control over pacing.

![A GIF showing slomore usage](./gifs/slomore.gif)

## Introduction

Slomore is a pager (like `more`, or `less`) that slows down screen output.

This is useful when making tutorials where command line tools spew lots of output that scrolls by too fast. If you're capturing the output for use in a video (or gif) without `slomore`, your video recorder may 'miss' frames making the output appear 'jumpy'.

## Installation

Slomore is written in Rust. Binary builds are available with tagged [releases](https://github.com/popey/slomore/releases).

## Install the snap

```bash
snap install slomore
```

## Snap source identity

The snap pins an immutable application commit. Its version keeps the distance
and abbreviated Git commit after the nearest release tag; development code is not
labelled as the tagged release. Review the source commit, recipe version and
`SLOMORE_BUILD_VERSION` together when updating. The packaged `--version` uses that
build identity; other builds fall back to Cargo's package version.

CI runs a locked build, official snap review, strict installation and tests with
owned stdin covering output, pacing, initial lines, option/environment precedence,
invalid arguments and empty input. Stable promotion remains manual.

## Build from source

Compile using `cargo`.

```bash
git clone https://github.com/popey/slomore
cd slomore
cargo build --release
```

Copy the binary to your `$PATH`.

```bash
cp target/release/slomore /usr/local/bin
```

## Usage

Run `slomore --help` to see the current command-line options:

```text
Usage: slomore [OPTIONS]

Options:
  -s, --seconds-per-line <SECONDS>  Set delay in seconds between lines. Must be greater than 0.
  -l, --lines-per-second <LINES>    Set the number of lines to display per second. Must be greater than 0.
  -i, --initial-lines <LINES>       Set the number of initial lines to display without delay.
      --burst-size <LINES>          Set lines per burst. Must be greater than 0; requires burst-pause.
      --burst-pause <SECONDS>       Set extra pause between bursts in seconds. Must be greater than 0; requires burst-size.
  -h, --help                        Print help
  -V, --version                     Print version
```

### Pipe command output to `slomore`

slomore outputs 10 lines per second by default.

```bash
find /bin | slomore
```

![find /bin piped through slomore](./gifs/findpipeslomore.gif)

### Change output speed

slomore supports speeding up and slowing down the output by setting 'lines per second' or 'seconds per line'. 

**Faster**

```bash
export SLOMORE_LINES_PER_SECOND=20
find /bin | slomore
```

![Speed up output](./gifs/findpipeslomore20.gif)

**Slower**

```bash
export SLOMORE_SECONDS_PER_LINE=2
find /bin | slomore
```

![Slow down output](./gifs/findpipeslomore2.gif)

### Show initial lines immediately

Use `--initial-lines` or `SLOMORE_INITIAL_LINES` to fill the first few lines without delay, then start the slow scrolling.

```bash
seq 1 20 | slomore --initial-lines 5 --lines-per-second 2
```

```bash
export SLOMORE_INITIAL_LINES=5
seq 1 20 | slomore --lines-per-second 2
```

![Initial lines output immediately before slow scrolling](./gifs/initial-lines.gif)

### Scroll in bursts

Use `--burst-size` and `--burst-pause` to leave time to read between groups of
lines. For example, print groups of three lines at 250 ms per line, with an
additional one-second pause between groups:

```bash
seq 1 20 | slomore --seconds-per-line 0.25 --burst-size 3 --burst-pause 1
```

Both burst settings are required and must be greater than zero. The pause is in
seconds and accepts fractions. You can also set them with environment variables:

```bash
export SLOMORE_BURST_SIZE=3
export SLOMORE_BURST_PAUSE=1
seq 1 20 | slomore --lines-per-second 4
```

Each command-line burst option overrides its matching environment variable;
you can combine one option with the other environment variable. Without burst
settings, scrolling keeps its usual pace.

The first group starts immediately. Every paced line retains its normal delay,
including the final line; the burst pause is added only when another group
follows. Empty input and the final group incur no extra burst pause. With
`--initial-lines`, those initial lines appear immediately and do not count
towards the burst size; grouping starts with the first paced line.

## Repo Automation

The installed and native regression scripts both require Python 3 and PyYAML
(`sudo apt-get install python3-yaml`). Run the optimized guards with
`python3 -O -m unittest discover -s scripts -p 'test_installed_guards.py'` and the
installed checks with `python3 -O scripts/installed-test.py`. For a native rehearsal,
build with the recipe's `SLOMORE_BUILD_VERSION` and pass `--binary PATH` instead.
The tests check that the version hash, pinned source and build version agree, and
that pacing resumes on a seventh line after a six-line initial burst, for both
the CLI option and environment variable.

This repository uses Repo Assist to triage issues and suggest small, focused maintenance changes. Automated suggestions should still be reviewed like any other contribution before merging.

## Caveats

I am an open-source enthusiast and self-taught coder creating projects driven by curiosity and a love for problem-solving. The code may have bugs or sharp edges. Kindly let me know if you find one, via an [issue](https://github.com/popey/slomore/issues). Thanks.
