"""Analyze E1-B1 bounded FIFO capacity runs from preserved raw ROS logs."""
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS = ROOT / 'analysis'
FIGURES = ROOT / 'figures'


def read_csv(path):
    if not path.exists():
        return []
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def val(row, key, default=None):
    x = row.get(key)
    return default if x in (None, '') else float(x)


def quantile(values, p):
    values = sorted(values)
    if not values:
        return None
    x = (len(values) - 1) * p
    lo, hi = math.floor(x), math.ceil(x)
    return values[lo] + (values[hi] - values[lo]) * (x - lo)


def describe(values):
    values = [float(x) for x in values if x is not None and math.isfinite(float(x))]
    return {'mean': statistics.mean(values) if values else None,
            'median': quantile(values, .5), 'min': min(values) if values else None,
            'max': max(values) if values else None,
            'stddev': statistics.stdev(values) if len(values) > 1 else None,
            'n': len(values)}


def write_csv(path, rows):
    fields = list(rows[0]) if rows else []
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def full_intervals(events, capacity):
    """Return waiting-queue full episodes; depth excludes the worker's active task."""
    ordered = sorted(enumerate(events), key=lambda pair: (int(pair[1].get('time_monotonic_ns') or 0), pair[0]))
    opened = None
    intervals = []
    episodes = 0
    for _, row in ordered:
        event = row.get('event')
        depth = int(row['queue_depth']) if row.get('queue_depth') not in (None, '') else None
        stamp = int(row['time_monotonic_ns']) if row.get('time_monotonic_ns') else None
        if event == 'enqueue' and depth == capacity and opened is None:
            opened = stamp
            episodes += 1
        elif event == 'dequeue' and depth is not None and depth < capacity and opened is not None:
            intervals.append((opened, stamp))
            opened = None
    if opened is not None:
        end = max((int(e['time_monotonic_ns']) for e in events if e.get('time_monotonic_ns')), default=opened)
        intervals.append((opened, end))
    return intervals, episodes


def queue_slope(events, start, end):
    points = [(int(r['time_monotonic_ns']), int(r['queue_depth'])) for r in events
              if r.get('event') in ('enqueue', 'dequeue', 'queue_overflow')
              and r.get('time_monotonic_ns') and start <= int(r['time_monotonic_ns']) <= end]
    if len(points) < 2:
        return None
    xs = [(t - start) / 1e9 for t, _ in points]
    ys = [depth for _, depth in points]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    denom = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom if denom else 0.0


def clipped_duration(intervals, start, end):
    return sum(max(0, min(b, end) - max(a, start)) for a, b in intervals) / 1e6


def analyze_run(path):
    cfg = read_json(path / 'config.json')
    replay = read_json(path / 'replay_state.json')
    state = read_json(path / 'run_status.json')
    scheduler = read_json(path / 'scheduler_state.json')
    summary = read_json(path / 'summary.json')
    inputs = read_csv(path / 'inputs.csv')
    received = read_csv(path / 'perception_received.csv')
    events = read_csv(path / 'scheduler_events.csv')
    perception = read_csv(path / 'perception.csv')
    pub_events = read_csv(path / 'detection_publish_events.csv')
    callbacks = read_csv(path / 'detection_received.csv')
    decisions = read_csv(path / 'decisions.csv')
    start = int(replay['observation_start_monotonic_ns'])
    end = int(replay['observation_end_monotonic_ns'])
    arrivals = [r for r in events if r['event'] == 'scheduler_arrival']
    enqueues = [r for r in events if r['event'] == 'enqueue']
    dequeues = [r for r in events if r['event'] == 'dequeue']
    overflows = [r for r in events if r['event'] == 'queue_overflow']
    processing_errors = [r for r in events if r['event'] == 'processing_error']
    callback_entries = [r for r in callbacks if r['event'] == 'callback_entry']
    callback_exits = [r for r in callbacks if r['event'] == 'callback_exit']
    parse_ok = [r for r in callback_exits if r.get('parse_status') == 'success']
    parse_failures = [r for r in callback_exits if r.get('parse_status') != 'success']
    callback_done = [r for r in callback_exits if r.get('decision_status') == 'completed']
    callback_exceptions = [r for r in callback_exits if r.get('exception_type')]
    decision_log_failures = [r for r in callback_exits if r.get('decision_status') == 'decision_log_failed']
    publish_calls = [r for r in pub_events if r['event'] == 'publish_call']
    publish_returns = [r for r in pub_events if r['event'] == 'publish_return']
    waits = [float(r['queue_wait_ms']) for r in perception if r.get('queue_wait_ms') not in (None, '')]
    services = [float(r['worker_busy_time_ms']) for r in perception if r.get('worker_busy_time_ms') not in (None, '')]
    input_ids = {r.get('frame_id') for r in inputs}
    receive_ids = {r.get('frame_id') for r in received}
    pub_return_ids = {r.get('frame_id') for r in publish_returns}
    callback_ids = {r.get('frame_id') for r in callback_exits if r.get('frame_id')}
    successful_ids = {r.get('frame_id') for r in callback_done if r.get('frame_id')}
    rejected_ids = {r.get('frame_id') for r in overflows}
    intervals, full_episodes = full_intervals(events, int(cfg['scheduler_capacity']))
    terminal_task_times = [int(r['time_monotonic_ns']) for r in events
                           if r.get('event') == 'task_complete' and r.get('time_monotonic_ns')]
    fifo_terminal_ns = max(terminal_task_times) if terminal_task_times else end
    aoi_per_frame = []
    for r in callback_exits:
        aoi_per_frame.append({'frame_id': r.get('frame_id', ''),
                              'callback_entry_monotonic_ns': r.get('callback_entry_monotonic_ns', ''),
                              'decision_aoi_ms': r.get('decision_aoi_ms', ''),
                              'parse_status': r.get('parse_status', ''),
                              'decision_status': r.get('decision_status', ''),
                              'exception_type': r.get('exception_type', '')})
    with (path / 'decision_aoi_per_frame.csv').open('w', newline='', encoding='utf-8') as stream:
        fields = ['frame_id','callback_entry_monotonic_ns','decision_aoi_ms','parse_status','decision_status','exception_type']
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader(); writer.writerows(aoi_per_frame)
    resources = summary.get('resources', {}).get('by_role_and_phase', {})
    def cpu(role):
        return resources.get(role, {}).get('active', {}).get('cpu_one_core_time_mean_percent')
    def rss(role):
        return resources.get(role, {}).get('active', {}).get('rss_peak_mb')
    active_decisions = int(summary.get('decision_count_in_window', 0))
    accepted = len(enqueues)
    final_success = len(decisions)
    row = {
        'run': path.name, 'fps': int(cfg['fps']), 'capacity_waiting_tasks': int(cfg['scheduler_capacity']),
        'run_state': state.get('state'), 'observation_sec': replay.get('duration_sec'),
        'actual_input_fps': summary.get('input_fps'), 'perception_received_fps': summary.get('perception_received_fps'),
        'scheduler_arrival_fps': len(arrivals) / float(replay.get('duration_sec') or 1),
        'input_publish_count': len(inputs), 'perception_received_count': len(received),
        'scheduler_arrival_count': len(arrivals), 'enqueue_accepted_count': accepted,
        'active_dequeue_count': sum(start <= int(r['time_monotonic_ns']) <= end for r in dequeues),
        'active_perception_complete_count': sum(start <= int(r.get('perception_publish_complete_monotonic_ns') or 0) <= end for r in perception),
        'active_decision_complete_count': active_decisions,
        'decision_fps_active': summary.get('decision_fps'),
        'drain_decision_count': max(0, final_success - active_decisions), 'final_decision_count': final_success,
        'perception_complete_final_count': len(perception), 'publish_call_count': len(publish_calls),
        'publish_return_count': len(publish_returns), 'decision_callback_entry_count': len(callback_entries),
        'decision_callback_exit_count': len(callback_exits), 'json_parse_success_count': len(parse_ok),
        'json_parse_failure_count': len(parse_failures), 'decision_callback_completed_count': len(callback_done),
        'decision_callback_exception_count': len(callback_exceptions),
        'decision_log_failure_count': len(decision_log_failures),
        'image_subscriber_missing_count': len(input_ids - receive_ids),
        'detection_handoff_publish_return_without_callback_count': len(pub_return_ids - callback_ids),
        'detection_callback_frame_missing_from_publish_return_count': len(callback_ids - pub_return_ids),
        'fifo_overflow_count': len(overflows), 'overflow_reason_queue_full_reject_new_count': sum(r.get('error') == 'queue_full_reject_new' for r in overflows),
        'overflow_reason_mismatch_count': sum(r.get('error') != 'queue_full_reject_new' for r in overflows),
        'scheduler_drop_count': scheduler.get('scheduler_drop_count'), 'processing_error_count': len(processing_errors),
        'application_rejection_rate': len(overflows) / len(arrivals) if arrivals else 0,
        'final_completion_rate_of_accepted': final_success / accepted if accepted else None,
        'max_queue_depth': scheduler.get('max_queue_depth'), 'queue_depth_slope_frames_per_sec': queue_slope(events, start, end),
        'queue_full_event_count': full_episodes,
        'queue_full_duration_total_ms': clipped_duration(intervals, int(replay.get('observation_start_monotonic_ns', start)), int(max([end] + [b for _, b in intervals]))),
        'queue_full_duration_active_ms': clipped_duration(intervals, start, end),
        'queue_wait_p50_ms': quantile(waits,.5), 'queue_wait_p95_ms': quantile(waits,.95), 'queue_wait_max_ms': max(waits) if waits else None,
        'worker_service_p50_ms': quantile(services,.5), 'worker_service_p95_ms': quantile(services,.95),
        'aoi_time_weighted_mean_ms': summary.get('aoi_time_mean_ms'),
        'aoi_time_weighted_p95_ms': summary.get('aoi_time_p95_ms'), 'aoi_peak_ms': summary.get('aoi_peak_ms'),
        'decision_latency_p50_ms': summary.get('decision_end_to_end_latency_in_window_p50_ms'),
        'decision_latency_p95_ms': summary.get('decision_end_to_end_latency_in_window_p95_ms'),
        'worker_busy_sec': scheduler.get('worker_busy_time_sec'), 'worker_idle_sec': scheduler.get('worker_idle_time_sec'),
        'queue_drain_after_window_end_ms': max(0.0, (fifo_terminal_ns - end) / 1e6),
        'worker_drain_duration_ms': summary.get('worker_drain_duration_ms'),
        'perception_cpu_active_one_core_pct': cpu('perception'), 'perception_rss_peak_active_mb': rss('perception'),
        'decision_cpu_active_one_core_pct': cpu('decision'), 'decision_rss_peak_active_mb': rss('decision'),
        'validation_valid': read_json(path/'validation.json').get('valid'),
        'queue_depth_series_csv': f'formal/{path.name}/scheduler_events.csv',
    }
    return row, intervals, events, waits, services


def aggregate_rows(rows):
    metrics = [k for k in rows[0] if k not in {'run','fps','capacity_waiting_tasks','run_state','observation_sec','queue_depth_series_csv','validation_valid'}]
    result=[]
    groups=defaultdict(list)
    for r in rows: groups[(r['fps'],r['capacity_waiting_tasks'])].append(r)
    for (fps,k), group in sorted(groups.items()):
        row={'fps':fps,'capacity_waiting_tasks':k,'replicate_count':len(group),'completed_run_count':sum(x['run_state']=='completed' for x in group),'all_valid':all(x['validation_valid'] is True for x in group)}
        for metric in metrics:
            d=describe([x.get(metric) for x in group])
            for stat in ('mean','median','min','max','stddev'):
                row[f'{stat}_{metric}']=d[stat]
        result.append(row)
    return result


def save_figures(rows, all_runs):
    COLORS={105:'#2878b5',120:'#d9534f'}
    # Input FPS -> decision output FPS by capacity.
    fig,ax=plt.subplots(figsize=(8,5),constrained_layout=True)
    for fps in (105,120):
        subset=[r for r in rows if r['fps']==fps]
        xs=[r['capacity_waiting_tasks'] for r in subset]
        med=[r['median_decision_fps_active'] for r in subset]
        lo=[r['min_decision_fps_active'] for r in subset]
        hi=[r['max_decision_fps_active'] for r in subset]
        ax.errorbar(xs,med,yerr=[[m-l for m,l in zip(med,lo)],[h-m for m,h in zip(med,hi)]],marker='o',capsize=3,label=f'{fps} FPS',color=COLORS[fps])
    ax.set_xscale('log',base=2);ax.set_xticks([1,4,16,64,512],labels=['1','4','16','64','512'])
    ax.set(xlabel='Application FIFO capacity K (waiting tasks)',ylabel='Decision FPS in 30 s active window',title='Bounded FIFO capacity vs decision throughput');ax.grid(alpha=.25);ax.legend()
    fig.savefig(FIGURES/'capacity_decision_fps.png',dpi=180);plt.close(fig)
    # AoI.
    fig,ax=plt.subplots(figsize=(8,5),constrained_layout=True)
    for fps in (105,120):
        subset=[r for r in rows if r['fps']==fps];xs=[r['capacity_waiting_tasks'] for r in subset]
        ax.plot(xs,[r['median_aoi_time_weighted_mean_ms'] for r in subset],marker='o',color=COLORS[fps],label=f'{fps} FPS mean AoI')
        ax.plot(xs,[r['median_aoi_time_weighted_p95_ms'] for r in subset],marker='s',linestyle='--',color=COLORS[fps],label=f'{fps} FPS P95 AoI')
    ax.set_xscale('log',base=2);ax.set_xticks([1,4,16,64,512],labels=['1','4','16','64','512']);ax.set_yscale('log')
    ax.set(xlabel='Application FIFO capacity K (waiting tasks)',ylabel='AoI (ms, log scale)',title='Bounded FIFO capacity vs decision-side AoI');ax.grid(alpha=.25,which='both');ax.legend(fontsize=8)
    fig.savefig(FIGURES/'capacity_aoi.png',dpi=180);plt.close(fig)
    # Rejection and final completion ratios.
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),constrained_layout=True)
    for fps in (105,120):
        subset=[r for r in rows if r['fps']==fps];xs=[r['capacity_waiting_tasks'] for r in subset]
        axes[0].plot(xs,[r['mean_application_rejection_rate']*100 for r in subset],marker='o',color=COLORS[fps],label=f'{fps} FPS')
        axes[1].plot(xs,[r['mean_final_completion_rate_of_accepted']*100 for r in subset],marker='o',color=COLORS[fps],label=f'{fps} FPS')
    for ax in axes: ax.set_xscale('log',base=2);ax.set_xticks([1,4,16,64,512],labels=['1','4','16','64','512']);ax.grid(alpha=.25);ax.legend()
    axes[0].set(xlabel='Capacity K',ylabel='Rejected arrivals (%)',title='Application rejection rate')
    axes[1].set(xlabel='Capacity K',ylabel='Accepted tasks completed (%)',title='Final completion rate')
    fig.savefig(FIGURES/'capacity_rejection_completion.png',dpi=180);plt.close(fig)
    # Queue depth versus time, all 3 replicates, separate load and capacity rows.
    for fps in (105,120):
        fig,axes=plt.subplots(5,1,figsize=(10,12),sharex=True,constrained_layout=True)
        for ax,k in zip(axes,(1,4,16,64,512)):
            for r in all_runs:
                if r['fps']!=fps or r['capacity_waiting_tasks']!=k:continue
                p=ROOT/'formal'/r['run']/'scheduler_events.csv'; events=read_csv(p)
                run_cfg=read_json(ROOT/'formal'/r['run']/'replay_state.json');start=int(run_cfg['observation_start_monotonic_ns'])
                points=[(0.0,0)]
                for e in events:
                    if e['event'] not in ('enqueue','dequeue','queue_overflow'):continue
                    points.append(((int(e['time_monotonic_ns'])-start)/1e9,int(e['queue_depth'])))
                points.sort(key=lambda x:x[0])
                ax.step([x for x,_ in points],[y for _,y in points],where='post',alpha=.7,label=r['run'].split('_')[-1])
            ax.axhline(k,color='black',ls=':',alpha=.65);ax.set_ylabel(f'K={k}\ndepth');ax.set_ylim(bottom=0);ax.grid(alpha=.2);ax.legend(fontsize=7,ncol=3)
        axes[-1].set_xlabel('Seconds from replay observation start');fig.suptitle(f'{fps} FPS queue depth time series (all replicates)')
        fig.savefig(FIGURES/f'queue_depth_time_{fps}fps.png',dpi=180);plt.close(fig)
    # Queue wait distributions pooled by fps/capacity, showfliers=False keeps plot readable.
    fig,axes=plt.subplots(1,2,figsize=(13,5),constrained_layout=True)
    for ax,fps in zip(axes,(105,120)):
        data=[];labels=[]
        for k in (1,4,16,64,512):
            vals=[x for r in all_runs if r['fps']==fps and r['capacity_waiting_tasks']==k for x in r['waits']]
            data.append(vals);labels.append(str(k))
        ax.boxplot(data,tick_labels=labels,showfliers=False,whis=(5,95));ax.set_title(f'{fps} FPS');ax.set_xlabel('Capacity K');ax.set_ylabel('Queue wait (ms)');ax.grid(axis='y',alpha=.2)
    fig.suptitle('Queue wait distributions across completed accepted tasks')
    fig.savefig(FIGURES/'queue_wait_by_capacity.png',dpi=180);plt.close(fig)
    # Drain and queue-full duration.
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),constrained_layout=True)
    for fps in (105,120):
        subset=[r for r in rows if r['fps']==fps];xs=[r['capacity_waiting_tasks'] for r in subset]
        axes[0].plot(xs,[r['median_queue_drain_after_window_end_ms'] for r in subset],marker='o',color=COLORS[fps],label=f'{fps} FPS')
        axes[1].plot(xs,[r['median_queue_full_duration_active_ms'] for r in subset],marker='o',color=COLORS[fps],label=f'{fps} FPS')
    for ax in axes: ax.set_xscale('log',base=2);ax.set_xticks([1,4,16,64,512],labels=['1','4','16','64','512']);ax.grid(alpha=.25);ax.legend()
    axes[0].set(xlabel='Capacity K',ylabel='Drain time (ms)',title='30 s window end to queue empty')
    axes[1].set(xlabel='Capacity K',ylabel='Full duration in active window (ms)',title='Queue-full time')
    fig.savefig(FIGURES/'capacity_drain_queue_full.png',dpi=180);plt.close(fig)


def main():
    formal=ROOT/'formal'
    runs=[]
    for path in sorted(formal.iterdir()):
        if path.is_dir() and (path/'config.json').exists():
            row,intervals,events,waits,services=analyze_run(path)
            runs.append(row)
    # Re-read vectors only for plotting distributions and per-run time series.
    all_runs=[]
    for row in runs:
        p=formal/row['run']
        waits=[float(x['queue_wait_ms']) for x in read_csv(p/'perception.csv') if x.get('queue_wait_ms')]
        services=[float(x['worker_busy_time_ms']) for x in read_csv(p/'perception.csv') if x.get('worker_busy_time_ms')]
        all_runs.append({**row,'waits':waits,'services':services})
    write_csv(ANALYSIS/'metrics_per_run.csv',runs)
    aggregate=aggregate_rows(runs)
    write_csv(ANALYSIS/'metrics_by_capacity.csv',aggregate)
    # Long-form full-duration queue-depth series and per-frame decision AoI are raw outputs per run.
    summary={'experiment':'E1-B1 Bounded FIFO (reject-new)','run_count':len(runs),'completed_runs':sum(r['run_state']=='completed' for r in runs),'valid_runs':sum(r['validation_valid'] is True for r in runs),'processing_errors_total':sum(r['processing_error_count'] or 0 for r in runs),'fifo_overflow_total':sum(r['fifo_overflow_count'] or 0 for r in runs),'all_accepted_tasks_finally_completed':all(r['final_completion_rate_of_accepted']==1 for r in runs),'groups':aggregate}
    (ANALYSIS/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    save_figures(aggregate,all_runs)
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
