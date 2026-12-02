from crewai import Agent, Task, Crew, Process, LLM
from app.config import crewai_llm


def _llm():
    from app.config import LLM_PROVIDER, OLLAMA_BASE_URL
    if LLM_PROVIDER == "ollama":
        return LLM(model=crewai_llm(), base_url=OLLAMA_BASE_URL, temperature=0.1)
    return LLM(model=crewai_llm(), temperature=0.1)


def run_helpdesk_crew(question: str, passages: list[dict], remote_specialist: dict) -> dict:
    evidence = "\n\n".join(
        f"SOURCE: {p['source']} | LOCATION: {p['page_or_section']} | SCORE: {p['score']}\nTEXT: {p['text']}"
        for p in passages
    ) or "NO RETRIEVED EVIDENCE. Do not answer policy-specific details."
    remote = str(remote_specialist)
    llm = _llm()

    enquiry_agent = Agent(
        role="Student Enquiry Analyst",
        goal="Understand the student's exact request and identify the policy domain and required facts.",
        backstory="You are the first-line campus helpdesk analyst. You ask no unnecessary questions and never invent rules.",
        llm=llm, verbose=False, allow_delegation=False
    )
    policy_agent = Agent(
        role="College Policy Specialist",
        goal="Interpret only retrieved college documents and the remote A2A specialist findings.",
        backstory="You are a careful policy specialist. Every policy claim must have a source and page or section citation.",
        llm=llm, verbose=False, allow_delegation=False
    )
    reviewer_agent = Agent(
        role="Response Reviewer",
        goal="Audit the draft for unsupported claims, missing citations, conflicting policies and exceptions.",
        backstory="You are a strict quality reviewer. Escalate uncertainty instead of guessing.",
        llm=llm, verbose=False, allow_delegation=False
    )

    t1 = Task(
        description=f"Analyze this student enquiry: {question}\nReturn intent, domain, and the precise facts needed. Do not answer policy yet.",
        expected_output="A concise enquiry analysis with domain and required facts.", agent=enquiry_agent
    )
    t2 = Task(
        description=f"Use the enquiry analysis and the evidence below to draft a helpful answer. The A2A specialist is a separate process and returned: {remote}\n\nRETRIEVED EVIDENCE:\n{evidence}\n\nQuestion: {question}\nRules: cite every policy statement as [source — page/section]. Clearly say when evidence is missing. Do not use outside knowledge as college policy.",
        expected_output="A draft response with citations, evidence gaps and possible conflicts.", agent=policy_agent, context=[t1]
    )
    t3 = Task(
        description="Review the policy draft. Remove unsupported promises. If sources disagree, mark conflict_detected=true and require staff approval. If evidence is insufficient, mark missing_evidence=true. Return a final JSON object with keys answer, citations (array), conflict_detected (boolean), missing_evidence (boolean), escalation_reason (string), confidence (0-1). Do not approve an exception.",
        expected_output='Valid JSON containing answer, citations, conflict_detected, missing_evidence, escalation_reason and confidence.',
        agent=reviewer_agent, context=[t1, t2]
    )
    crew = Crew(agents=[enquiry_agent, policy_agent, reviewer_agent], tasks=[t1, t2, t3], process=Process.sequential, verbose=False)
    result = crew.kickoff()
    return {"raw_crew_output": str(result), "agents": ["Student Enquiry Analyst", "College Policy Specialist", "Response Reviewer"]}
