"""Separate an inaccessible WSL build context from method installation errors."""
from pathlib import Path
from biopack import process


def missing_wsl_context(context, build_log):
    context=Path(context).resolve()
    distribution=process.wsl_distribution()
    if not distribution or not context.is_dir():return None
    runtime_path=process.linux_path(str(context))
    text=build_log.lower()
    exact=[f'path "{runtime_path}" not found',f"path '{runtime_path}' not found"]
    if 'unable to prepare context' not in text or not any(s.lower() in text for s in exact):return None
    result=dict(condition='existing_controller_context_unavailable_to_wsl_build',controller_path=str(context),runtime_path=runtime_path,
        distribution=distribution,controller_directory_exists=True,scientific_code_repair_appropriate=False,
        probe_scope='A subsequent read-only stat; a recovered path does not erase the original build failure')
    try:
        probe=process.run(['wsl.exe','--distribution',distribution,'--user','biopack','--exec','stat','-L','--',runtime_path],
            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
        result.update(probe_returncode=probe.returncode,runtime_path_currently_readable=probe.returncode==0,
            probe_stdout=probe.stdout[-4000:],probe_stderr=probe.stderr[-4000:])
    except (OSError,process.TimeoutExpired) as exc:
        result.update(probe_error=str(exc),runtime_path_currently_readable=None)
    return result
