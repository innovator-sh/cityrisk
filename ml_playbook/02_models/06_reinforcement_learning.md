# Reinforcement learning: when it applies, and when a bandit or supervised learning is the real answer

## Is it actually an RL problem?
RL is for **sequential decisions whose actions change future states**, with a reward that may be delayed.
Check before committing:
- Do actions affect what happens next? If not, it is a **contextual bandit** (or plain supervised learning
  with a decision layer).
- Is there a simulator or an environment you can interact with? If not, you are in **offline RL**, which is
  hard; often imitation learning or supervised learning on logged outcomes is safer.
- Is the reward well defined and measurable per step or per episode? If the "reward" is a business metric
  observed once a month, use supervised prediction + optimisation.
Most competition problems that mention "optimising a policy" are bandits or supervised + decision layer.

## Data handling for RL / bandits
- Log format: (state / context, action, reward, next state, done, behaviour-policy propensity).
- EDA: action distribution (coverage!), reward distribution and delay, episode lengths, state feature
  quality, propensity range (extreme propensities blow up off-policy estimates).
- Cleaning: the same rules as tabular for state features; align timestamps of actions and rewards; drop
  episodes with missing terminal information (or mark censored).
- Splits: by episode / user / time; never split inside an episode.

## Methods ladder
| Situation | Use |
|---|---|
| single-step decisions with feedback only on the chosen action | contextual bandit: LinUCB / Thompson sampling / GBDT reward models with exploration; evaluate with inverse-propensity or doubly-robust estimators |
| logged trajectories, no simulator | behaviour cloning (supervised) → conservative offline RL (CQL / IQL) only if coverage is good; evaluate off-policy with FQE |
| simulator available, discrete actions | DQN family (Double / Dueling DQN) |
| simulator available, continuous actions | PPO (robust default), SAC (sample-efficient) |
| sparse rewards | reward shaping from domain knowledge, curriculum, hindsight relabelling |
| LLM alignment / preference data | DPO-style preference optimisation or RLHF with a reward model; LoRA fine-tuning within licence and size limits |

## Practical rules
- Establish a **supervised baseline** first (predict the reward of each action from context; act greedily);
  most of the value is usually there.
- Reward hacking: inspect the top-reward episodes by hand.
- Evaluation is the hard part: off-policy estimates have high variance; report confidence intervals; A/B
  test in the real system when possible.
- Reproducibility: seeds for the environment and the agent; log every hyper-parameter; RL is unstable,
  run ≥ 3 seeds and report the spread.

## Linking to the rest of the playbook
State features follow `01_data/`; reward models are tabular models (`02_tabular_models.md`); calibration
matters for Thompson sampling; the decision layer (`09_decision_layer.md`) is where exploration and
business constraints (budgets, fairness caps) are enforced.
