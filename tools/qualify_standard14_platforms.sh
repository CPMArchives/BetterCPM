#!/bin/sh
# Run in a clean Standard 1.4 source checkout. All writable media are private.
set -eu
cd "$(dirname "$0")/.."
action=${1:?expected build, test or desktop}
platform=${2:?expected a platform}
: "${OUT:?set OUT to a fresh absolute directory outside the checkout}"
case "$OUT" in /*) ;; *) echo "OUT must be absolute" >&2; exit 2 ;; esac
mkdir -p "$OUT"
run_tool() {
    script=$1
    shift
    python3 -Bu "tools/$script.py" "$@"
}
case "$action" in
    build|test|desktop) ;;
    *) echo "unknown action" >&2; exit 2 ;;
esac
case "$platform" in
    trs80gp|trs80m2) ;;
    *) if [ "$action" = desktop ]; then echo "desktop requires a TRS-80" >&2; exit 2; fi ;;
esac
work=$OUT/$platform
case "$platform" in
    cpmsim)
        if [ "$action" = build ]; then
            run_tool build_distribution --target z80pack --simulator "${SIM:?}" \
                --work "$work/work" --output "$work/out"
        else
            set -- "$work"/out/release-*/z80pack
            test "$#" = 1
            run_tool qualify_standard14_cpmsim --image "$1/BetterCPM-Distribution-z80pack-332K.dsk" \
                --simulator "${SIM:?}" --suite "${SUITE:?}" --output "$work/xsub"
        fi ;;
    trs80gp|trs80m2)
        media=$work/systems/$platform
        if [ "$action" = build ]; then
            run_tool prepare_release_13 --target "$platform" --output "$work" --simulator "${SIM:?}"
        elif [ "$action" = desktop ]; then
            run_tool smoke_release_13 --system "$media" --output "$work/desktop-smoke"
            run_tool test_release_13_install --system "$media" --output "$work/desktop-install"
        else
            if [ "$platform" = trs80gp ]; then
                staged=$work/work/trs80gp
                (cd "$staged" && python3 -B tools/test_bios.py && python3 -B tools/test_model4_raw_geometry.py)
            else
                staged=$work/work/profiles/model2-fullram/trs80m2
                run_tool test_model2_sysgen_target "$staged"
                for job in character_routes record_io controller; do
                    run_tool "test_model2_$job" "$staged/build/trs80m2"
                done
                run_tool test_model2_screen "$staged" --legacy "$OUT/trs80gp/work/trs80gp/build"
            fi
            run_tool qualify_trs80_z80 --system "$media" --staged "$staged" --output "$work/z80"
        fi ;;
    altair|cromemco|imsai)
        if [ "$action" = build ]; then
            set --
            if [ "$platform" = imsai ]; then set -- --collection; fi
            run_tool "build_$platform" --release --work "$work" "$@"
        else
            case "$platform" in
                altair) emulator=${ALT:?} ;;
                cromemco) emulator=${CRO:?} ;;
                imsai) emulator=${IMS:?} ;;
            esac
            runner=qualify_${platform}_release
            if [ "$platform" = imsai ]; then runner=qualify_imsai_platform; fi
            run_tool "$runner" --build-root "$work/profiles/$platform-fullram/$platform" \
                --simulator "$emulator" --suite "${SUITE:?}" --output "$work/qualified"
        fi ;;
    romwbw)
        if [ "$action" = build ]; then
            run_tool build_romwbw --release --work "$work"
        else
            run_tool qualify_romwbw_release --workspace "$work/profiles/romwbw-hbios/romwbw" \
                --simulator "${WB:?}/romwbw_emu/src/romwbw_emu" --rom "$WB/emu_avw.rom" \
                --suite "${SUITE:?}" --output "$work/qualified"
        fi ;;
    kaypro-ii|kaypro-iv)
        model=${platform#kaypro-}
        if [ "$action" = build ]; then
            run_tool kaypro_release --model "$(printf %s "$model" | tr '[:lower:]' '[:upper:]')" --work "$work"
        else
            for job in startup system admin admin_refusals utilities display ansi guards display_guards; do
                run_tool "test_kaypro_$job" --image-dir "$work/profiles/$platform/kaypro/build/kaypro" \
                    --emulator-home "${KAY:?}" --output "$work/$job"
            done
            for phase in init copy check protected-check refusals guards; do
                set -- --phase "$phase"
                if [ "$phase" = init ]; then set -- "$@" --phase abort; fi
                run_tool test_kaypro_disks --image-dir "$work/profiles/$platform/kaypro/build/kaypro" \
                    --emulator-home "$KAY" --output "$work/disks-$phase" "$@"
            done
        fi ;;
    *) echo "unknown platform $platform" >&2; exit 2 ;;
esac
