"""Mutation target discovery, LPT partitioning, and JobSpec builder mixin."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hexaqual.domain.testing import MutationEngine
from hexaqual.utils.mutation_slicing import (
    DEFAULT_GREMLIN_MUTANT_TIMEOUT,
    DEFAULT_MAX_CLUSTER_SLICES,
    DEFAULT_MAX_OPERATOR_SHARDS,
    DEFAULT_MAX_SLICE_WEIGHT,
    DEFAULT_OPERATOR_SHARD_WEIGHT,
    estimate_file_mutation_weight,
    estimate_file_operator_weights,
    partition_operators_lpt,
    partition_targets_lpt,
    split_heavy_operator_group,
)


class _MutationJobMixin:
    """Mixin building sharded mutation JobSpecs and gremlins/mutmut commands."""

    if TYPE_CHECKING:
        _user_id: str

    def _collect_mutation_targets(self, package_dir: Path) -> list[str]:
        """Discover candidate Python source files within package directory.

        Args:
            package_dir: Base package directory.

        Returns:
            List of relative source file paths.
        """
        src_dir = package_dir / "src"
        search_root = src_dir if src_dir.is_dir() else package_dir
        targets: list[str] = []
        for py_file in sorted(search_root.rglob("*.py")):
            if "__pycache__" in py_file.parts or py_file.name == "__init__.py":
                continue
            try:
                rel = py_file.relative_to(package_dir)
                targets.append(str(rel))
            except ValueError:
                targets.append(py_file.name)
        return targets

    def _partition_targets(
        self,
        targets: list[str],
        slice_count: int,
        *,
        package_dir: Path | None = None,
        max_slice_weight: int | None = None,
        max_slices: int | None = None,
    ) -> list[list[str]]:
        """Partition target file list into AST-weighted LPT slice groups.

        Args:
            targets: List of relative file paths.
            slice_count: Minimum number of slice groups (bounded by file count).
            package_dir: Optional package directory used to compute AST mutation
                weights for each target file on disk.
            max_slice_weight: Optional per-slice AST weight cap enabling
                heavy-file isolation and dynamic slice expansion.
            max_slices: Upper bound on slices when capacity-capped expansion is
                active (defaults to ``max(slice_count, DEFAULT_MAX_CLUSTER_SLICES)``).

        Returns:
            List of partitioned file lists ordered heaviest-first (LPT).
        """
        if not targets:
            return [[]]
        if slice_count <= 1 and max_slice_weight is None:
            return [targets]

        weighted = [
            (
                estimate_file_mutation_weight(package_dir / target)
                if package_dir is not None
                else 1,
                target,
            )
            for target in targets
        ]
        upper_bound = (
            max(slice_count, max_slices)
            if max_slices is not None
            else max(slice_count, DEFAULT_MAX_CLUSTER_SLICES)
        )
        packed = partition_targets_lpt(
            weighted,
            min_slices=max(1, slice_count),
            max_slices=upper_bound,
            max_slice_weight=max_slice_weight,
        )
        return [paths for _weight, paths in packed] or [[]]

    def _expand_operator_shards(
        self,
        package_dir: Path,
        group: list[str],
        operators: Sequence[str] | None,
    ) -> list[list[str] | None]:
        """Sub-shard slices containing heavy files across gremlin operators."""
        if operators:
            cleaned = [op.strip() for op in operators if op.strip()]
            return [cleaned] if cleaned else [None]
        if not group:
            return [None]
        is_multi_file = len(group) > 1
        existing_paths = [package_dir / rel for rel in group if (package_dir / rel).is_file()]
        if not is_multi_file and not any(
            estimate_file_mutation_weight(path) >= DEFAULT_OPERATOR_SHARD_WEIGHT
            for path in existing_paths
        ):
            return [None]
        weight_paths = existing_paths or (
            [package_dir / rel for rel in group] if is_multi_file else []
        )
        combined_weights: dict[str, int] = {}
        for path in weight_paths:
            for op, weight in estimate_file_operator_weights(path).items():
                combined_weights[op] = combined_weights.get(op, 0) + weight
        op_shards = partition_operators_lpt(
            combined_weights, max_shards=DEFAULT_MAX_OPERATOR_SHARDS
        )
        shards: list[list[str] | None] = list(op_shards)
        return shards if len(shards) > 1 else [None]

    def _expand_group_shards(
        self,
        package_dir: Path,
        group: list[str],
        operators: Sequence[str] | None,
        *,
        is_gremlins: bool,
    ) -> list[tuple[list[str], list[str] | None]]:
        """Expand a target group into ``(sub_group, operator_shard)`` pairs."""
        if not is_gremlins:
            return [(group, None)]
        op_shard_list = self._expand_operator_shards(package_dir, group, operators)
        expanded: list[tuple[list[str], list[str] | None]] = []
        for op_shard in op_shard_list:
            for sub_group in split_heavy_operator_group(package_dir, group, op_shard):
                expanded.append((sub_group, op_shard))
        return expanded

    def _build_mutation_job_specs(
        self,
        run_id: str,
        package_dir: Path,
        repo_root: Path,
        collateral_id: str | None,
        engine: MutationEngine,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        targets: Sequence[str] | None = None,
        operators: Sequence[str] | None = None,
        mutant_timeout: int | None = None,
        prescan_workers: int | None = None,
        coverage_timeout: int | None = None,
    ) -> list[dict[str, Any]]:
        """Construct constituent JobSpecs for mutation testing across worker slots.

        Args:
            run_id: Parent run identifier.
            package_dir: Directory path of package to mutate.
            repo_root: Enclosing repository root.
            collateral_id: Optional CAS collateral bundle ID.
            engine: Mutation engine to use.
            reset_cache: Whether to clear incremental analysis cache.
            workers: Number of mutation workers.
            numprocesses: Baseline test worker count.
            batch_size: Gremlins per worker batch.
            report_file: Path to write the JSON report.
            targets: Optional explicit relative source file paths to mutate.
            operators: Optional subset of gremlin mutation operator names.
            mutant_timeout: Optional per-mutant timeout in seconds.
            prescan_workers: Optional sharded coverage pre-scan worker count.
            coverage_timeout: Optional coverage pre-scan timeout in seconds.

        Returns:
            List of JobSpec dictionaries.
        """
        try:
            rel_cwd = package_dir.relative_to(repo_root)
        except ValueError:
            rel_cwd = package_dir.resolve()

        resolved_targets: list[str] = []
        min_slices = 1
        max_slice_weight: int | None = None
        is_gremlins = engine == MutationEngine.GREMLINS or str(engine).lower() == "gremlins"
        if is_gremlins:
            resolved_targets = (
                [t.strip() for t in targets if t.strip()]
                if targets
                else self._collect_mutation_targets(package_dir)
            )
            max_slice_weight = DEFAULT_MAX_SLICE_WEIGHT
            if isinstance(workers, int) and workers > 1:
                min_slices = workers
            elif workers == "auto" or workers is None:
                min_slices = 1

        target_groups = self._partition_targets(
            resolved_targets,
            min_slices,
            package_dir=package_dir,
            max_slice_weight=max_slice_weight,
            max_slices=max(min_slices, DEFAULT_MAX_CLUSTER_SLICES),
        )
        job_specs: list[dict[str, Any]] = []

        for idx, group in enumerate(target_groups):
            expanded_pairs = self._expand_group_shards(
                package_dir, group, operators, is_gremlins=is_gremlins
            )
            for op_idx, (sub_group, op_shard) in enumerate(expanded_pairs):
                job_specs.append(
                    self._build_single_mutation_job_spec(
                        run_id=run_id,
                        package_dir=package_dir,
                        rel_cwd=rel_cwd,
                        collateral_id=collateral_id,
                        engine=engine,
                        reset_cache=reset_cache and idx == 0 and op_idx == 0,
                        workers=workers,
                        numprocesses=numprocesses,
                        batch_size=batch_size,
                        report_file=report_file,
                        target_files=sub_group if sub_group else None,
                        operators=op_shard,
                        mutant_timeout=mutant_timeout,
                        prescan_workers=prescan_workers,
                        coverage_timeout=coverage_timeout,
                        idx=idx,
                        op_idx=op_idx,
                        has_op_shards=len(expanded_pairs) > 1,
                    )
                )

        return job_specs

    def _build_single_mutation_job_spec(
        self,
        *,
        run_id: str,
        package_dir: Path,
        rel_cwd: Path,
        collateral_id: str | None,
        engine: MutationEngine,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        target_files: list[str] | None,
        operators: list[str] | None,
        mutant_timeout: int | None,
        prescan_workers: int | None,
        coverage_timeout: int | None,
        idx: int,
        op_idx: int,
        has_op_shards: bool,
    ) -> dict[str, Any]:
        """Build a single mutation JobSpec dictionary for a slice/operator shard."""
        cmd, args = self._build_mutation_command(
            package_dir=package_dir,
            engine=engine,
            reset_cache=reset_cache,
            workers=workers,
            numprocesses=numprocesses,
            batch_size=batch_size,
            report_file=report_file,
            target_files=target_files,
            operators=operators,
            mutant_timeout=mutant_timeout,
            prescan_workers=prescan_workers,
            coverage_timeout=coverage_timeout,
        )
        base_suffix = f"{idx}-op{op_idx}" if has_op_shards else str(idx)
        if target_files:
            target_digest = hashlib.sha256(
                "|".join(sorted(target_files)).encode("utf-8")
            ).hexdigest()[:8]
            id_suffix = f"{target_digest}-{base_suffix}"
        else:
            id_suffix = base_suffix
        group_path = (
            ["packages", package_dir.name, f"batch-{idx}"]
            if has_op_shards
            else ["packages", package_dir.name]
        )
        job_spec: dict[str, Any] = {
            "id": f"job-{run_id}-{package_dir.name}-{id_suffix}",
            "run_id": run_id,
            "name": f"mutation-{package_dir.name}-batch-{base_suffix}",
            "command": cmd,
            "args": args,
            "group_path": group_path,
            "env": {
                "PYTHONUNBUFFERED": "1",
                "HEXAQUEUE_CWD": str(rel_cwd),
            },
            "resources": {"cpus": 2, "ram_mb": 2048},
            "tags": [
                f"package:{package_dir.name}",
                f"owner:{self._user_id}",
                "type:mutation",
            ],
            "user": self._user_id,
        }
        if collateral_id:
            job_spec["collateral_ids"] = [collateral_id]
        return job_spec

    def _build_gremlins_args(
        self,
        *,
        package_dir: Path,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        target_files: list[str] | None,
        operators: Sequence[str] | None,
        mutant_timeout: int | None,
        prescan_workers: int | None,
        coverage_timeout: int | None,
    ) -> list[str]:
        """Build pytest-gremlins argument vector for a remote cluster job."""
        args = ["--rootdir=.", "-o", "addopts=", "--gremlins"]
        if target_files:
            args.append(f"--gremlin-targets={','.join(target_files)}")
        op_items = [op.strip() for op in (operators or ()) if op.strip()]
        if op_items:
            args.append(f"--gremlin-operators={','.join(op_items)}")
        if reset_cache:
            args.append("--gremlin-clear-cache")
        args.append(f"--gremlin-workers={workers if workers is not None else 'auto'}")
        if batch_size is not None and batch_size > 1:
            args.append(f"--gremlin-batch-size={batch_size}")
            args.append("--gremlin-batch")
        eff_prescan = prescan_workers if prescan_workers is not None else 4
        eff_cov_timeout = coverage_timeout if coverage_timeout is not None else 300
        eff_mutant_timeout = (
            mutant_timeout if mutant_timeout is not None else DEFAULT_GREMLIN_MUTANT_TIMEOUT
        )
        args.extend(
            [
                f"--gremlin-prescan-workers={eff_prescan}",
                f"--gremlin-coverage-timeout={eff_cov_timeout}",
                f"--gremlin-mutant-timeout={eff_mutant_timeout}",
                "-m",
                "not demo and not e2e and not integration",
                "-n",
                str(numprocesses) if numprocesses is not None else "auto",
            ]
        )
        if report_file is not None:
            args.append(f"--gremlins-html-dir={report_file.parent}")
        args.append("--gremlin-report=json,console")
        if (package_dir / "tests" / "unit").is_dir():
            args.append("tests/unit")
        return args

    def _build_mutation_command(
        self,
        package_dir: Path,
        engine: MutationEngine,
        reset_cache: bool,
        workers: int | str | None,
        numprocesses: int | str | None,
        batch_size: int | None,
        report_file: Path | None,
        target_files: list[str] | None = None,
        operators: Sequence[str] | None = None,
        mutant_timeout: int | None = None,
        prescan_workers: int | None = None,
        coverage_timeout: int | None = None,
    ) -> tuple[str, list[str]]:
        """Construct executable command and arguments for mutation testing."""
        if engine == MutationEngine.GREMLINS or str(engine).lower() == "gremlins":
            args = self._build_gremlins_args(
                package_dir=package_dir,
                reset_cache=reset_cache,
                workers=workers,
                numprocesses=numprocesses,
                batch_size=batch_size,
                report_file=report_file,
                target_files=target_files,
                operators=operators,
                mutant_timeout=mutant_timeout,
                prescan_workers=prescan_workers,
                coverage_timeout=coverage_timeout,
            )
            return "pytest", args

        return "mutmut", ["run"]
