"""Prospective experiment budgets around the unchanged production model provider.

The Codex CLI reports tokens after a call. These are observed stopping thresholds,
not a fictitious provider-enforced hard token quota. Missing usage fails closed.
"""
from datetime import datetime,timezone
import time
from biopack.packaging.model import Model
from biopack.common import require,read_json,write_json


class ExperimentModel(Model):
    def __init__(self,config,folder,system_prompt=None,api_key=None):
        super().__init__(dict(config),folder,system_prompt,api_key)
        for name in ('max_calls','max_total_input_tokens','max_total_output_tokens','max_wall_seconds'):
            value=self.config.get(name);require(type(value) is int and value>0,'E_MODEL_CONFIG',name+' must be a positive integer')
        self.budget_path=self.folder/'experiment-budget.json'
        if self.budget_path.exists():
            self.budget=read_json(self.budget_path)
            require(self.budget['limits']==self.limits(),'E_FROZEN','Experiment budgets changed on resume')
        else:
            self.budget=dict(started_unix=time.time(),started_utc=datetime.now(timezone.utc).isoformat(),limits=self.limits(),
                enforcement={'calls':'before each call','wall':'remaining time caps each model subprocess; whole packaging stages need the harness wall guard',
                'tokens':'reported usage after each call, stop before subsequent call; provider may overshoot one call',
                'missing_usage':'stop, do not infer zero tokens'},actual_provider_model=None,monetary_cost=None)
            write_json(self.budget_path,self.budget)

    def limits(self):
        return {k:self.config[k] for k in ('max_calls','max_total_input_tokens','max_total_output_tokens','max_wall_seconds')}

    def totals(self):
        inputs=outputs=0;missing=[]
        for i,c in enumerate(self.usage['calls']):
            u=c.get('usage')
            if not isinstance(u,dict):missing.append(i);continue
            a=u.get('input_tokens',u.get('prompt_tokens'));b=u.get('output_tokens',u.get('completion_tokens'))
            if type(a) is not int or type(b) is not int or min(a,b)<0:missing.append(i);continue
            inputs+=a;outputs+=b  # Cached input is already included in provider input_tokens.
        return dict(calls=len(self.usage['calls']),input_tokens=inputs,output_tokens=outputs,usage_missing_calls=missing,
            elapsed_seconds=max(0,time.time()-self.budget['started_unix']))

    def record(self):
        self.budget['observed']=self.totals();write_json(self.budget_path,self.budget)
        return self.budget['observed']

    def remaining_seconds(self):return self.config['max_wall_seconds']-self.totals()['elapsed_seconds']

    def ask(self,purpose,payload,schema):
        totals=self.record()
        require(not totals['usage_missing_calls'],'E_MODEL_USAGE_UNKNOWN','Cannot continue a token-budgeted experiment without provider usage')
        require(totals['calls']<self.config['max_calls'],'E_MODEL_BUDGET','Call limit reached')
        require(totals['input_tokens']<self.config['max_total_input_tokens'] and totals['output_tokens']<self.config['max_total_output_tokens'],'E_MODEL_BUDGET','Reported token stopping threshold reached')
        remaining=self.remaining_seconds();require(remaining>0,'E_MODEL_BUDGET','Experiment model wall budget exhausted')
        prior=self.config.get('timeout_seconds',360);self.config['timeout_seconds']=min(prior,max(0.1,remaining))
        try:
            result=super().ask(purpose,payload,schema)
            totals=self.record()
            require(not totals['usage_missing_calls'],'E_MODEL_USAGE_UNKNOWN','Provider did not report token use; result retained but not accepted as budget-compliant')
            require(totals['input_tokens']<=self.config['max_total_input_tokens'] and totals['output_tokens']<=self.config['max_total_output_tokens'],'E_MODEL_BUDGET','Call exceeded observed token threshold; preserve overshoot and reject budget compliance')
            require(self.remaining_seconds()>=0,'E_MODEL_BUDGET','Call exceeded experiment wall budget')
            return result
        finally:
            self.config['timeout_seconds']=prior;self.record()
