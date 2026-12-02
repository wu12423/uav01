import unittest

from uav01_collaboration.service_estimator import RollingEstimator
from uav01_collaboration.simulator import DiscreteEventSimulator, SimulationContext
from uav01_collaboration.policies import BoundedFifoPolicy
from uav01_collaboration.task import TaskSpec, TaskView
from uav01_collaboration.worker import SingleWorker
from uav01_collaboration.metrics import aoi_time_metrics


def spec(task_id, scheduler, service, source=None):
    source = scheduler if source is None else source
    return TaskSpec(task_id, "test", int(task_id[1:]), 0, source, scheduler, service, "unit_test")


def run(tasks, policy="fifo_k4", capacity=4, deadline=100, h=0,
        estimator="rolling_p90_n50", basis="e2e", active=100):
    sink=[]
    sim=DiscreteEventSimulator(tasks, [1.0]*50, policy, capacity, deadline,
        basis, h, "h0" if h == 0 else "h_fixed", estimator, 1.0, active,
        task_sink=sink.append)
    metrics, _ = sim.run()
    return metrics, {x["task_id"]:x for x in sink}


class SimulatorTests(unittest.TestCase):
    def test_idle_worker_starts_immediately(self):
        metrics, tasks=run([spec("t1",0,10)])
        self.assertEqual(tasks["t1"]["service_start_time_ms"],0)
        self.assertEqual(tasks["t1"]["queue_wait_ms"],0)
        self.assertEqual(metrics["completed_count"],1)

    def test_fifo_service_order(self):
        events=[]
        sim=DiscreteEventSimulator([spec("t1",0,5),spec("t2",1,5),spec("t3",2,5)],
            [1]*50,"fifo_k4",4,100,event_sink=events.append)
        sim.run()
        starts=[x["task_id"] for x in events if x["event"]=="task_service_start"]
        self.assertEqual(starts,["t1","t2","t3"])

    def test_queue_full_rejects_new(self):
        metrics,tasks=run([spec("t1",0,10),spec("t2",1,10),spec("t3",2,10)],capacity=1)
        self.assertEqual(tasks["t3"]["task_status"],"queue_full_rejected")
        self.assertEqual(metrics["queue_full_reject_count"],1)
        self.assertEqual(metrics["total_discard_count"],1)
        self.assertAlmostEqual(metrics["total_discard_rate"],1/3)
        self.assertEqual(metrics["max_queue_depth"],1)

    def test_latest_only_replaces_waiter(self):
        metrics,tasks=run([spec("t1",0,10),spec("t2",1,10),spec("t3",2,10)],
                          policy="latest_only",capacity=1)
        self.assertEqual(tasks["t2"]["task_status"],"superseded")
        self.assertEqual(tasks["t3"]["task_status"],"completed_on_time")
        self.assertEqual(metrics["superseded_count"],1)
        self.assertEqual(metrics["conservation_unaccounted_count"],0)

    def test_deadline_feasible_admission(self):
        metrics,tasks=run([spec("t1",0,2)],policy="deadline_aware_fifo",deadline=10)
        self.assertEqual(tasks["t1"]["task_status"],"completed_on_time")
        self.assertEqual(metrics["admission_reject_count"],0)

    def test_deadline_infeasible_admission_rejected(self):
        sim=DiscreteEventSimulator([spec("t1",0,5)],[100]*50,
            "deadline_aware_fifo",4,50)
        metrics,rows=sim.run()
        self.assertEqual(metrics["admission_reject_count"],1)
        self.assertEqual(metrics["completed_count"],0)

    def test_task_may_become_expired_before_start(self):
        metrics,tasks=run([spec("t1",0,10),spec("t2",0,1)],
            policy="deadline_aware_fifo",capacity=1,deadline=5)
        self.assertEqual(tasks["t1"]["task_status"],"completed_late")
        self.assertEqual(tasks["t2"]["task_status"],"expired")
        self.assertEqual(metrics["expiration_drop_count"],1)
        self.assertEqual(metrics["deadline_miss_rate_completed"],1.0)

    def test_late_completion_is_not_an_expiration(self):
        metrics,tasks=run([spec("t1",0,10)],deadline=5)
        self.assertEqual(tasks["t1"]["task_status"],"completed_late")
        self.assertEqual(metrics["expiration_drop_count"],0)
        self.assertEqual(metrics["deadline_miss_rate_arrivals"],1.0)
        self.assertEqual(metrics["late_completion_fraction_of_arrivals"],1.0)

    def test_estimator_updates_only_after_service_completion(self):
        metrics,tasks=run([spec("t1",0,10),spec("t2",11,5)],
            estimator="ewma_alpha_0_1",deadline=100)
        self.assertEqual(tasks["t1"]["estimated_at_start_ms"],1.0)
        self.assertAlmostEqual(tasks["t2"]["estimated_at_admission_ms"],1.9)

    def test_rolling_estimator_causal_update(self):
        est=RollingEstimator([2.0]*50,50,.9)
        before=est.predict(TaskView("x","r",0,0,0,0,100),0)
        self.assertEqual(before,2.0)
        for _ in range(50):
            est.observe(10.0)
        after=est.predict(TaskView("y","r",1,0,1,1,100),1)
        self.assertGreater(after,before)
        self.assertEqual(len(est.history),50)

    def test_remaining_service_boundaries(self):
        worker=SingleWorker(); worker.start("x",10,12)
        self.assertEqual(worker.remaining_estimate(10),12)
        self.assertEqual(worker.remaining_estimate(15),7)
        self.assertEqual(worker.remaining_estimate(22),0)
        self.assertEqual(worker.remaining_estimate(30),0)

    def test_handoff_zero_and_fixed(self):
        m0,t0=run([spec("t1",0,2)],h=0,deadline=4)
        mh,th=run([spec("t1",0,2)],h=3,deadline=4)
        self.assertEqual(t0["t1"]["actual_finish_time_ms"],2)
        self.assertEqual(th["t1"]["actual_finish_time_ms"],5)
        self.assertEqual(m0["deadline_miss_rate_arrivals"],0)
        self.assertEqual(mh["deadline_miss_rate_arrivals"],1)

    def test_same_time_completion_dispatches_queued_task_before_arrival(self):
        events=[]
        tasks=[spec("t1",0,10),spec("t2",1,10),spec("t3",10,1)]
        DiscreteEventSimulator(tasks,[1]*50,"fifo_k2",2,100,event_sink=events.append).run()
        starts={x["task_id"]:x["time_ms"] for x in events if x["event"]=="task_service_start"}
        self.assertEqual(starts["t2"],10)
        self.assertEqual(starts["t3"],20)

    def test_scheduler_deadline_differs_from_e2e(self):
        task=spec("t1",5,1,source=0)
        e2e,_=run([task],policy="deadline_aware_fifo",deadline=5.5,basis="e2e")
        scheduler,_=run([task],policy="deadline_aware_fifo",deadline=5.5,basis="scheduler")
        self.assertEqual(e2e["admission_reject_count"],1)
        self.assertEqual(scheduler["completed_count"],1)

    def test_active_window_and_drain_are_separate(self):
        metrics,tasks=run([spec("t1",99,2)],deadline=100,active=100)
        self.assertEqual(metrics["active_completed_count"],0)
        self.assertEqual(metrics["decision_drain_after_input_ms"],1)
        self.assertEqual(tasks["t1"]["task_status"],"completed_on_time")

    def test_arrival_terminal_conservation(self):
        metrics,_=run([spec("t1",0,10),spec("t2",1,10),spec("t3",2,10)],capacity=1)
        self.assertEqual(metrics["scheduler_arrival_count"],
                         metrics["conservation_accounted_count"])
        self.assertEqual(metrics["conservation_unaccounted_count"],0)

    def test_refreshed_queue_predictions_use_current_estimator_only(self):
        class Estimator:
            value = 8.0
            def predict(self, task_view, now_ms):
                return self.value
        class Worker:
            idle = True
            current_task_id = None
            def remaining_estimate(self, now_ms): return 0.0
        estimator=Estimator(); policy=BoundedFifoPolicy("fifo_k4",4)
        queued=TaskView("t1","test",1,0,0,0,100,estimated_service_time_ms=13.0)
        policy.on_arrival(queued,0,None)
        frozen=SimulationContext(estimator,Worker(),{},policy,0.0,"frozen")
        estimator.value=6.0
        frozen.refresh_waiting_estimates(10.0)
        self.assertEqual(queued.estimated_service_time_ms,13.0)
        refreshed=SimulationContext(estimator,Worker(),{},policy,0.0,"refreshed")
        refreshed.refresh_waiting_estimates(11.0)
        self.assertEqual(queued.estimated_service_time_ms,6.0)

    def test_aoi_ignores_late_older_update(self):
        metrics=aoi_time_metrics([(10,10),(15,5)],10,20)
        self.assertEqual(metrics["mean_ms"],5.0)
        self.assertEqual(metrics["peak_ms"],10.0)


if __name__ == "__main__":
    unittest.main()
