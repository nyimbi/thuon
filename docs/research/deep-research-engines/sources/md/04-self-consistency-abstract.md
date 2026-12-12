Computer Science > Computation and Language
  [Submitted on 21 Mar 2022 (
    [v1](https://arxiv.org/abs/2203.11171v1)), last revised 7 Mar 2023 (this version, v4)]Title:Self-Consistency Improves Chain of Thought Reasoning in Language Models
[View PDF](/pdf/2203.11171)
[HTML (experimental)](https://arxiv.org/html/2203.11171v4)
Abstract:Chain-of-thought prompting combined with pre-trained large language models has achieved encouraging results on complex reasoning tasks. In this paper, we propose a new decoding strategy, self-consistency, to replace the naive greedy decoding used in chain-of-thought prompting. It first samples a diverse set of reasoning paths instead of only taking the greedy one, and then selects the most consistent answer by marginalizing out the sampled reasoning paths. Self-consistency leverages the intuition that a complex reasoning problem typically admits multiple different ways of thinking leading to its unique correct answer. Our extensive empirical evaluation shows that self-consistency boosts the performance of chain-of-thought prompting with a striking margin on a range of popular arithmetic and commonsense reasoning benchmarks, including GSM8K (+17.9%), SVAMP (+11.0%), AQuA (+12.2%), StrategyQA (+6.4%) and ARC-challenge (+3.9%).
Submission history
From: Xuezhi Wang [[view email](/show-email/df4e8897/2203.11171)]
[[v1]](/abs/2203.11171v1)Mon, 21 Mar 2022 17:48:52 UTC (7,808 KB)
[[v2]](/abs/2203.11171v2)Wed, 6 Apr 2022 04:40:11 UTC (12,644 KB)
[[v3]](/abs/2203.11171v3)Tue, 4 Oct 2022 16:46:29 UTC (12,968 KB)
[v4] Tue, 7 Mar 2023 17:57:37 UTC (12,751 KB)
Additional Features
References & Citations
    
    Loading...
Bibliographic and Citation Tools
            Bibliographic Explorer (
        [What is the Explorer?](https://info.arxiv.org/labs/showcase.html#arxiv-bibliographic-explorer))
            Connected Papers (
        [What is Connected Papers?](https://www.connectedpapers.com/about))
            Litmaps (
        [What is Litmaps?](https://www.litmaps.co/))
            scite Smart Citations (
        [What are Smart Citations?](https://www.scite.ai/))Code, Data and Media Associated with this Article
            alphaXiv (
        [What is alphaXiv?](https://alphaxiv.org/))
            CatalyzeX Code Finder for Papers (
        [What is CatalyzeX?](https://www.catalyzex.com))
            DagsHub (
        [What is DagsHub?](https://dagshub.com/))
            Gotit.pub (
        [What is GotitPub?](http://gotit.pub/faq))
            Hugging Face (
        [What is Huggingface?](https://huggingface.co/huggingface))
            ScienceCast (
        [What is ScienceCast?](https://sciencecast.org/welcome))Demos
Recommenders and Search Tools
              Influence Flower (
          [What are Influence Flowers?](https://influencemap.cmlab.dev/))
              CORE Recommender (
          [What is CORE?](https://core.ac.uk/services/recommender))arXivLabs: experimental projects with community collaborators
arXivLabs is a framework that allows collaborators to develop and share new arXiv features directly on our website.
Both individuals and organizations that work with arXivLabs have embraced and accepted our values of openness, community, excellence, and user data privacy. arXiv is committed to these values and only works with partners that adhere to them.
Have an idea for a project that will add value for arXiv's community? [Learn more about arXivLabs](https://info.arxiv.org/labs/index.html).