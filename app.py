import re
import streamlit as st
import os
import dotenv
from groq import Groq

# Load variables from .env so API keys never need to be hard-coded in source.
dotenv.load_dotenv()

# Central place to tune the Groq model and how many web results we surface.
GROQ_MODEL = "llama-3.1-8b-instant"
MAX_SEARCH_RESULTS = 5

SYSTEM_PROMPT = (
    "You are a helpful AI research assistant. Answer questions using the web search results provided. "
    "Always cite sources with numbers like [1], [2], etc. Mention if you are uncertain."
)


def search_web(query: str, max_results: int = MAX_SEARCH_RESULTS) -> list[dict]:
    # Tavily returns clean text snippets and URLs, making it ideal for RAG. Truncating content keeps context size manageable for the LLM.
    try:
        payload = st.session_state.tavily_client.search(query, max_results=max_results)
        normalized: list[dict] = []
        for result in payload.get("results", []):
            text = result.get("content") or ""
            normalized.append(
                {
                    "title": result.get("title", ""),
                    "url": result.get("url", ""),
                    "content": text[:500],
                }
            )
        return normalized
    except Exception:
        return []


def generate_answer(query: str, search_results: list[dict]) -> tuple[str, float, list[dict]]:
    # Returns (answer text, confidence score, search hits) so the UI can log sources beside that assistant turn.
    # Groq exposes an OpenAI-compatible chat API, so we can keep the structured messages list without flattening prompts.
    # We inject search results as numbered context so the model can cite them inline with [1], [2], etc.
    # Confidence is approximated from how many hits we had, whether the model hedges, and citation markers in the reply.
    context_blocks: list[str] = []
    for i, result in enumerate(search_results):
        title = result.get("title", "")
        url = result.get("url", "")
        body = result.get("content", "")
        context_blocks.append(f"[{i + 1}] {title} – {url}\n{body}")
    context = "\n\n".join(context_blocks)

    st.session_state.messages.append(
        {
            "role": "user",
            "content": (
                f"Web search results:\n{context}\n\nUser question: {query}\n"
                f"Answer with inline citations like [1]."
            ),
        }
    )

    completion = st.session_state.groq_client.chat.completions.create(
        model=GROQ_MODEL,
        messages=st.session_state.messages,
    )
    reply = completion.choices[0].message.content or ""

    results = search_results
    if not results:
        score = 0.0
    else:
        lowered = reply.lower()
        if "uncertain" in lowered or "not sure" in lowered:
            score = min(1.0, len(results) / 5) * 0.6 + 0.4
        else:
            cited = {int(match) for match in re.findall(r"\[(\d+)\]", reply)}
            valid_cites = {idx for idx in cited if 1 <= idx <= len(results)}
            score = min(1.0, len(valid_cites) / len(results))

    st.session_state.messages.append({"role": "assistant", "content": reply})
    return reply, score, search_results


# Sidebar keeps secrets out of the codebase while still letting you paste keys in the UI.
if "groq_key" not in st.session_state:
    st.session_state["groq_key"] = os.getenv("GROQ_API_KEY") or ""
if "tavily_key" not in st.session_state:
    st.session_state["tavily_key"] = os.getenv("TAVILY_API_KEY") or ""

with st.sidebar:
    st.header("🔑 API Configuration")
    st.text_input("Groq API Key", type="password", key="groq_key")
    st.text_input("Tavily API Key", type="password", key="tavily_key")

# The messages list follows OpenAI's chat format to keep the full conversation for the model.
# The system prompt instructs the model to cite sources and express uncertainty.
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

# We store sources per assistant reply so each answer can show its own sources without clutter.
# The sources_log list aligns with the assistant messages so we can retrieve them later.
if "sources_log" not in st.session_state:
    st.session_state.sources_log = []

# Stores user questions for context tracking; wired into follow-up behavior later.
if "conversation_context" not in st.session_state:
    st.session_state.conversation_context = []

if "last_question" not in st.session_state:
    st.session_state.last_question = ""

if not st.session_state.get("groq_key") or not st.session_state.get("tavily_key"):
    st.warning("Add both your Groq and Tavily API keys in the sidebar to continue.")
    # st.stop() halts the script before downstream API calls that would error without keys.
    st.stop()

if "groq_key" in st.session_state and "tavily_key" in st.session_state:
    from tavily import TavilyClient

    # Build each API client once per session and reuse it to save memory and skip repeat auth handshakes.
    if "tavily_client" not in st.session_state:
        st.session_state.tavily_client = TavilyClient(api_key=st.session_state.tavily_key)
    if "groq_client" not in st.session_state:
        st.session_state.groq_client = Groq(api_key=st.session_state.groq_key)

    # Main workspace: branded header plus a short hint about what the copilot can do.
    st.title("Thrifty AI Research Copilot")
    st.caption("Ask open-ended research questions and the copilot will search the web, synthesize sources, and cite them inline.")

    # Replay the visible thread (everything except the hidden system priming message).
    assistant_msg_index = 0
    for msg in st.session_state.messages:
        if msg["role"] == "system":
            continue
        role = "assistant" if msg["role"] == "assistant" else "user"
        with st.chat_message(role):
            st.write(msg["content"])
            if msg["role"] == "assistant":
                if assistant_msg_index < len(st.session_state.sources_log):
                    stored_sources = st.session_state.sources_log[assistant_msg_index]
                    if stored_sources:
                        with st.expander("📚 Sources"):
                            for item in stored_sources:
                                title = item.get("title") or "Untitled"
                                url = item.get("url") or ""
                                st.markdown(f"- [{title}]({url})")
                assistant_msg_index += 1

    # Capture free-form research questions from the anchored chat composer.
    if prompt := st.chat_input("Ask a research question..."):
        # Persist the natural-language ask so the model history matches what the user saw.
        st.session_state.messages.append({"role": "user", "content": prompt})
        st.chat_message("user").write(prompt)

        last_user_question = st.session_state.last_question or ""
        prompt_lower = prompt.lower()
        pronoun_follow_up = bool(re.search(r"\b(it|they|that)\b", prompt_lower))
        prev_lower = last_user_question.lower()
        comparison_markers = (
            " vs ",
            " versus ",
            " v ",
            "compare ",
            " compared ",
            "comparison",
            "difference between",
            "better than",
            "which is better",
        )
        prev_was_comparison = any(marker in prev_lower for marker in comparison_markers)
        is_follow_up = bool(last_user_question and (pronoun_follow_up or prev_was_comparison))

        # By "deduplicating" context in the search query, we get better results for ambiguous follow-ups.
        if is_follow_up:
            query_with_context = f"{last_user_question} {prompt}"
        else:
            query_with_context = prompt

        # Tavily-backed retrieval step surfaced as feedback while URLs are resolved.
        with st.spinner("Searching the web..."):
            search_results = search_web(query_with_context)

        # Groq completion that ingests those snippets and drafts the cited narrative.
        with st.spinner("Generating answer..."):
            answer, confidence, sr = generate_answer(prompt, search_results)

        st.session_state.sources_log.append(sr)

        # Stream the final assistant turn plus a simple confidence readout for transparency.
        with st.chat_message("assistant"):
            st.write(answer)
            st.progress(min(max(confidence, 0.0), 1.0))
            st.write(f"Confidence: {confidence * 100:.1f}%")
            if sr:
                with st.expander("📚 Sources"):
                    for item in sr:
                        title = item.get("title") or "Untitled"
                        url = item.get("url") or ""
                        st.markdown(f"- [{title}]({url})")

        st.session_state.last_question = prompt

if __name__ == "__main__":
    # To run, use `streamlit run app.py`.
    pass
