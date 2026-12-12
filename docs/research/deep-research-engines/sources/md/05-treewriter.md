Alán Aspuru-Guzik at 
\metadata[Code][https://github.com/aspuru-guzik-group/TreeWriter](https://github.com/aspuru-guzik-group/TreeWriter)
1]Department of Computer Science, University of Toronto, Sandford Fleming Building, 10 King’s College Road, ON M5S 3G4, Toronto, Canada
2]Vector Institute for Artificial Intelligence, 661 University Ave. Suite 710, ON M5G 1M1, Toronto, Canada
3]Department of Chemistry, University of Toronto, Lash Miller Chemical Laboratories, 80 St. George Street, ON M5S 3H6, Toronto, Canada
4]Department of Mathematical and Computational Sciences, University of Toronto Mississauga, 3359 Mississauga Road, Deerfield Hall, ON L5L 1C6, Mississauga, Canada
5]Department of Materials Science & Engineering, University of Toronto, 184 College St., M5S 3E4, Toronto, Canada
6]Department of Chemical Engineering & Applied Chemistry, University of Toronto, 200 College St. ON M5S 3E5, Toronto, Canada
7]Acceleration Consortium, 700 University Ave., M7A 2S4, Toronto, Canada
8]Canadian Institute for Advanced Research (CIFAR), 661 University Ave., M5G 1M1, Toronto, Canada
9]NVIDIA, 431 King St W #6th, M5V 1K4, Toronto, Canada
TreeWriter: AI-Assisted Hierarchical Planning and Writing for Long-Form Documents
Abstract
Long documents pose many challenges to current intelligent writing systems. These include maintaining consistency across sections, sustaining efficient planning and writing as documents become more complex, and effectively providing and integrating AI assistance to the user. Existing AI co-writing tools offer either inline suggestions or limited structured planning, but rarely support the entire writing process that begins with high-level ideas and ends with polished prose, in which many layers of planning and outlining are needed. Here, we introduce TreeWriter, a hierarchical writing system that represents documents as trees and integrates contextual AI support. TreeWriter allows authors to create, save, and refine document outlines at multiple levels, facilitating drafting, understanding, and iterative editing of long documents. A built-in AI agent can dynamically load relevant content, navigate the document hierarchy, and provide context-aware editing suggestions. A within-subject study () comparing TreeWriter with Google Docs + Gemini on long-document editing and creative writing tasks shows that TreeWriter improves idea exploration/development, AI helpfulness, and perceived authorial control. A two-month field deployment () further demonstrated that hierarchical organization supports collaborative writing. Our findings highlight the potential of hierarchical, tree-structured editors with integrated AI support and provide design guidelines for future AI-assisted writing tools that balance automation with user agency.
1 Introduction
AI-assisted long-form writing presents unique challenges that extend beyond simple text generation, as this task requires managing information at scales that exceed human working memory [Kellogg (1996)](#bib.bib15). Unlike short-form writing, where authors can maintain a coherent mental representation of the entire text, long documents such as research grants, reports, or books demand sustained attention to structure, coherence, and dependencies across multiple sections. Writers often employ external cognitive scaffolds to mitigate these limitations. Common strategies include repeated readings to construct a cognitive map of the global text structure, adding annotations to the actual texts, and using professional writing tools. In collaborative contexts, the difficulty shifts toward sustaining a shared cognitive representation of the document, which requires aligning understanding across contributors. Collectively, these constraints underscore the need for AI systems that extend beyond local text generation, facilitating the higher-order processes of memory management, which is essential for effective long-form writing.
The recent advances in large language models (LLMs) create an opportunity to solve these challenges [OpenAI (2025a)](#bib.bib29); [OpenAI (2025b)](#bib.bib28); [Guo et al. (2025)](#bib.bib31); [Yang et al. (2025)](#bib.bib32); [Anthropic (2025)](#bib.bib33); [Comanici et al. (2025)](#bib.bib37).
Text can now be rapidly and automatically reconfigured across multiple representational forms, such as bullet points, continuous prose, or images, to facilitate human understanding and operating [Zhang et al. (2025)](#bib.bib3).
Current AI-assisted writing tools [Reza et al. (2025)](#bib.bib38) can be broadly categorized into two paradigms: inline suggestion editors that provide immediate text modifications within linear documents [Yuan et al. (2022)](#bib.bib4); [Chakrabarty et al. (2022)](#bib.bib5); [Reza et al. (2024)](#bib.bib6); [Yeh et al. (2024)](#bib.bib8), and conceptual editors that support planning and organization beyond direct text manipulation [Suh et al. (2024)](#bib.bib7); [Zhang et al. (2023)](#bib.bib9); [Siddiqui et al. (2025b)](#bib.bib1). While inline editors offer immediate assistance, they rely heavily on the ability of LLMs to reconstruct the hidden conceptual structure behind texts. Existing conceptual editors, although they expose the conceptual structure to the user, still lack methods to build further hierarchies of abstraction that support the efficient editing of longer documents (See [Section 2](#S2)).
To address these limitations, we introduce TreeWriter, a hierarchical writing system that integrates AI assistance with tree-based document organization. TreeWriter represents a document as a hierarchical tree, allowing authors to iteratively construct higher-level abstractions from detailed content with the help of AI, forming a multi-level representation of their document. Based on the tree structure, TreeWriter integrates a writing assistant that can operate on these levels, offering suggestions at multiple levels that maintain consistency between high-level plans and low-level text, thereby supporting both high-level conceptual reasoning and actual document editing throughout the writing process.
The development of the system was informed by a formative study involving six researchers who regularly produce long-form content. The study revealed three key challenges in AI-assisted writing: (1) structuring ideas and transforming them into text, (2) maintaining consistency across sections, and (3) verifying the accuracy and trustworthiness of AI-generated content. These findings informed the design of TreeWriter, focusing on three key objectives: supporting idea structuring and iterative drafting, ensuring cross-section consistency, and facilitating trustworthy AI collaboration.
We evaluated TreeWriter through both a comparative lab study and a two-month field deployment. In the lab study, we compared TreeWriter with Google Docs [Google (2025)](#bib.bib39) equipped with the Gemini assistant across two tasks: modifying a long article (approximately 4,000 words) and writing a new article (approximately 800 words). The results demonstrate that TreeWriter effectively supports both editing and drafting of long-form documents while allowing users to retain control over AI-generated content. In the field deployment, participants utilized TreeWriter in real-world collaborative writing projects over two months. Findings from this study suggest that TreeWriter can enhance team collaboration in co-authoring long documents.
The main contributions of this work are:
- 1. 
The design and implementation of TreeWriter, a novel writing system that demonstrates how a hierarchical document structure can be integrated with AI assistance to overcome the limitations of existing writing tools. 
- 2. 
A mixed-methods evaluation, which includes a controlled in-lab user study and a field deployment, demonstrates that TreeWriter is more effective than a standard linear editor for long document editing, creative writing and collaborative writing in many dimensions. 
- 3. 
A set of design recommendations for developing AI-assisted writing tools that support long-form document editing and balance automation with user control, informed by insights from our formative study and evaluation findings. 
2 Related Works
We organize related prior work along several dimensions: (1) the cognitive process of writing, (2) AI-assisted writing interfaces, and (3) document structure and hierarchical organization tools. By synthesizing insights from these areas, we identify recurring gaps between what cognitive theories of writing suggest and what existing tools provide—namely, the lack of support for hierarchical planning, cognitive offloading, and intelligent text manipulation at scale. These gaps directly motivate the design of TreeWriter.
2.1 The Cognitive Process of Writing
Hayes and Flower’s foundational cognitive model conceptualizes writing as a complex cognitive activity characterized by interwoven cycles of planning, text generation, and revision  [Flower and Hayes (1981)](#bib.bib14). Empirical studies have shown that in the planning stage, writers form hierarchical goals and often revisit these goals throughout the writing process [Flower and Hayes (1980)](#bib.bib13). In the text generation stage, writers translate ideas from the planning stage into concrete textual content  [Kellogg (1996)](#bib.bib15). In the revision stage, writers engage in surface-level editing, such as spelling and paraphrasing, as well as more complex structural changes that revise the text’s meaning [Faigley and Witte (1981)](#bib.bib41); [Sommers (1980)](#bib.bib42). During these cognitive processes, semantic, syntactic, and lexical information is stored on the fly within the writer’s working memory [Olive (2012)](#bib.bib30), so writers with greater working memory capacity tend to produce more fluent and coherent texts [Kellogg (1996)](#bib.bib15).
We draw two conclusions from this cognitive model of writing. First, because writing is a non-linear process, writers often need to revisit and revise intermediate content, such as sketches of arguments, structures, goals, and sub-goals, produced during the earlier stages of the writing process. These cognitive scaffolds guide the writing process, but do not appear in the final text. Therefore, preserving these cognitive scaffolds throughout the writing process is essential, as it enables writers to revisit and reflect on them. Second, because working memory is a bottleneck, interfaces that reduce the load on working memory have a positive impact on how writers plan and revise. Consequently, an effective writing tool must both support the capture and persistence of cognitive scaffolds and provide mechanisms that reduce cognitive load [Khurana et al. (2024)](#bib.bib40).
2.2 AI-assisted Writing Systems
A growing body of work has introduced systems that support human–AI co-writing [Reza et al. (2025)](#bib.bib38). These systems span the stages of the writing process — including planning [Siddiqui et al. (2025b)](#bib.bib1); [Zhang et al. (2023)](#bib.bib9); [Suh et al. (2024)](#bib.bib7), text generation [Suh et al. (2024)](#bib.bib7); [Yeh et al. (2024)](#bib.bib8); [Yuan et al. (2022)](#bib.bib4); [Chakrabarty et al. (2022)](#bib.bib5); [Masson et al. (2025)](#bib.bib2); [Zhang et al. (2023)](#bib.bib9), and revision [Reza et al. (2024)](#bib.bib6); [Masson et al. (2025)](#bib.bib2); [Yeh et al. (2024)](#bib.bib8); [Yuan et al. (2022)](#bib.bib4) — and are applied across diverse writing contexts. To facilitate analysis, we classify these works into two categories: (1) those that operate directly within the text to suggest edits or continuations, and (2) those that assist in planning, structure and idea guidance beyond surface-level edits. We refer to the first category as Inline Editors and the second as Conceptual Editors.
2.2.1 Inline Editors
Inline Editors embed LLM-based features directly within the document editing interface, providing users with immediate suggestions and modifications to their selected text content. Earlier works, such as Wordcraft  [Yuan et al. (2022)](#bib.bib4) and CoPoet  [Chakrabarty et al. (2022)](#bib.bib5), enable users to invoke LLMs to generate continuations based on selected text and/or a prompt. Wordcraft also allows for rewriting or elaborating in place within the document. Recent works have provided more sophisticated methods for LLM-assisted interactions within text. TextoShop  [Masson et al. (2025)](#bib.bib2) offers features such as rewriting, extending, shortening, style change, grammar checking, and text merging through a drawing-software-inspired interface. GhostWriter [Yeh et al. (2024)](#bib.bib8) also provides rewriting and extending features, but enhances these features through personalized style and context settings. ABScribe [Reza et al. (2024)](#bib.bib6) focuses on the revision stage of writing by providing an interface for generating, storing, and comparing multiple alternative versions of a selected passage adjacent to the original text. This allows the user to explore different phrasings and select the most appropriate option for their context.
Inline approaches face limitations. While these tools provide immediate suggestions for improvement and enable authors to refine or accept AI-generated rewrites on the spot, they typically operate at the sentence or paragraph level without considering broader document structure or hierarchical relationships beyond the user-selected content. Therefore, the common interaction pattern in current inline editors—manually selecting relevant text, inserting prompts, and regenerating content—does not generalize to long-form writing, as it requires repeated modifications that become tedious as the document size grows. Although users can technically select the entire document for LLM modification, they typically prefer fine-grained control over the generated content instead of handing it all to the model [Ippolito et al. (2022)](#bib.bib58); [Reza et al. (2025)](#bib.bib38).
2.2.2 Conceptual Editors.
In contrast to inline editors, conceptual editors support writing through higher-level structures and interactions in addition to inline text edits, focusing on planning, organization, and creative exploration. To facilitate idea exploration, Luminate [Suh et al. (2024)](#bib.bib7) utilizes a user-provided writing prompt to generate a collection of drafts, each comprising a particular set of labels belonging to dimensions such as setting or tone. This provides a structured view for exploring alternative drafts, as the user can organize drafts into clusters that share the same labels. Script&Shift [Siddiqui et al. (2025b)](#bib.bib1) offers a layered editing interface to support idea exploration. In Script&Shift, the user can create drafts that are stored as draggable editor windows called layers within a shared workspace. The system enables quick iterations on drafts by providing layer-level operations such as prompt-based rewriting, inter-layer comparison, child layers, and stacking layers together to visualize the final linear document. VISAR [Zhang et al. (2023)](#bib.bib9) supports visual writing planning by providing an interface that displays high-level arguments, discussion points, supporting evidence, and counterarguments as nodes in a tree connected by logical relationships. This allows the user to edit the draft by adding or modifying nodes in the tree.
While these systems elevate writing beyond direct text manipulation, they often operate within limited levels of abstraction. For instance, VISAR’s abstraction model is tightly coupled to argumentative writing and lacks generality for broader forms of creative or expository writing. Script&Shift allows adding child layers iteratively; however, its linked layers lack explicit abstraction relations, functioning more as annotations than abstractions, which limits the form of hierarchical structure. As a result, existing conceptual editors still fall short of supporting representing and operating multi-level abstraction of documents.
2.3 Document Structure and Organization Tools
Empirical studies have shown that writers who adopt a structured approach to writing consistently produce texts with better overall quality  [Smet et al. (2011)](#bib.bib44); [de Smet et al. (2012)](#bib.bib43); [Limpo and Alves (2018)](#bib.bib45); [Klein and Ehrhardt (2015)](#bib.bib46). For instance, students who repeatedly used electronic outlining tools developed clearer text structures and reported lower mental effort during writing [de Smet et al. (2012)](#bib.bib43). Similarly, students who plan with a structured outline that embeds the main arguments performed better than those who use an unstructured list of ideas [Limpo and Alves (2018)](#bib.bib45). When writing tasks are presented as a set of sub-goals, it is also found that fine-grained goals reduced cognitive load and improved reasoning compared to clustered goals [Klein and Ehrhardt (2015)](#bib.bib46).
Consistent with these findings, several existing tools incorporate various features that support a structured approach to writing. Scrivener [Literature and Latte (2025)](#bib.bib26) provides corkboard and outlining features. LaTeX-based systems such as Overleaf  [Hammersley and Lees-Miller (2025)](#bib.bib27) supports hierarchical section management. However, these tools either incorporate no AI functionality or restrict their assistance to in-line text improvements, lacking mechanisms that leverage inter-section relationships to provide structure-aware AI assistance.
TreeWriter contributes to this landscape by combining the strengths of both inline and conceptual editing paradigms with a tree-based hierarchical interface. In the document trees of TreeWriter, non-leaf nodes preserve cognitive scaffolds such as goals, outlines, and summaries, while the exported content, mostly from leaf nodes, corresponds to the final textual output. This design enables structured planning and reduces cognitive load when switching contexts between planning, text generation, and revision. Unlike existing inline editors that operate on individual text segments, TreeWriter features a chat-based, agentic writing assistant that operates on the nodes of the tree. This design enables TreeWriter to automate the “select–prompt–generate” interaction pattern across the document by leveraging its agentic capabilities to perform multi-step interactions to load the essential context and generate document content at both high and low levels.
| Wordcraft | Luminate | Textoshop | Script&Shift | VISAR | TreeWriter | |
|---|---|---|---|---|---|---|
| [Yuan et al. (2022)](#bib.bib4) | [Suh et al. (2024)](#bib.bib7) | [Masson et al. (2025)](#bib.bib2) | [Siddiqui et al. (2025b)](#bib.bib1) | [Zhang et al. (2023)](#bib.bib9) | (This work) | |
| Document structure | Linear | Linear | Linear | Node+Linear | Node+Linear | Node+Linear | 
| AI suggestion | Inline | Inline | Inline | Inline | Inline & Nodes | Inline & Nodes | 
| Node relation | – | – | – | Arbitrary | Logic-based | Abstract-based | 
| Progressive disclosure | – | – | – | Partial | Partial | Yes | 
3 Formative Study
To better understand the challenges of long-form writing and attitudes toward AI-assisted writing, we conducted a formative study with researchers who regularly produce long documents. Insights from this study directly informed the design of TreeWriter by highlighting pain points in document writing and surfacing user preferences for AI-assisted workflows.
3.1 Study Design and Participants
We recruited six participants through academic networks and personal connections (their anonymized information is available in [Appendix A](#A1)). Participants included graduate students and postdoctoral researchers who routinely produce documents exceeding ten pages in length, such as research articles, grant proposals, and technical reports. The study was conducted through an online structured survey that combined open-ended interview questions with Likert-scale questions. The complete list of questions is available in [Appendix B](#A2).
The interview questions focused on two main areas. The first explored the participants’ background and existing practices in academic writing. The participants were asked to describe their typical processes for working on long documents, the most significant challenges they face, and what features they wish for in writing tools to better support this work. The second area covered their perceptions of AI in writing. This section explored participants’ prior use of AI tools for writing tasks, the impact those tools had on their workflow, and their perspectives on what constitutes responsible AI support for collaborative writing. Likert-scale questions were aligned with these topics and served as a complementary supplement to the interview questions.
3.2 Findings
Analysis of responses revealed three recurring challenges that shaped the design of TreeWriter:
3.2.1 C1. Structuring Ideas and Transforming Them into Text
Participants described writing as an iterative cycle of outlining, expanding, and refining. F1 notes that “I usually start with a one-page draft and ask the AI to expand it into ten pages—it saves about a week of work.” A typical process (n=4) involved sketching a high-level structure (e.g., a short draft, outline, or mind map), drafting sections in collaboration with AI tools, and then engaging in human-led refinement to improve style, accuracy, and formatting. This iterative loop enabled authors to focus on high-level ideas while offloading more mechanical drafting tasks; however, it also highlighted gaps in tool support for structuring and navigating evolving ideas. Most participants (n=5) agreed or strongly agreed that writing long documents is often frustrating and that they frequently lose track of the overall structure, highlighting the need for writing tools that support high-level organization. For instance, one participant (F4) wished for, “I would like a more interactive writing tool that can guide me through the document-building process — taking a high-level outline as input and prompting me to fill in details.”
3.2.2 C2. Maintaining Consistency Across Sections
Ensuring coherence in terminology, argumentation, and narrative flow across sections was a persistent challenge. As one participant (F2) explained, “It’s challenging to correlate the context and keep high-quality writing consistent from beginning to end.” Participants (n=2) mentioned that maintaining coherence is challenging in long-form documents. Participants also envisioned tools to better preserve coherence across sections, for example, “a helper that can maintain long context and summarize what’s been written” (F2).
3.2.3 C3. Verifying Accuracy and Trustworthiness
Participants expressed concerns over the factual accuracy of using AI-generated text. As one participant warned, “AI tools sometimes cite fake or incorrect references, which causes a lot of trouble” (F3). They reported instances of hallucinated citations, misleading references, or technically inaccurate claims, all of which demanded substantial verification effort. Likert responses indicate participants were generally comfortable using AI to assist writing but showed more caution about trusting AI to draft content autonomously, highlighting the importance of verifiable outputs. As another participant emphasized, “Responsible AI should at least verify the authenticity and reliability of the references it provides” (F6).
3.3 Design Goals
Guided by insights from our formative study ([Section 3](#S3)), we designed TreeWriter to address the central challenges of long-form writing while ensuring responsible AI support. The resulting design goals map directly to the three challenges identified in the study.
- DG1: 
Support Idea Structuring and Iterative Drafting. Enable writers to organize their ideas hierarchically and develop them progressively into text. This involves creating outlines, structuring content across multiple levels, and supporting iterative expansion from high-level concepts to detailed paragraphs. 
- DG2: 
Ensure Consistency Across Sections. Promote coherence throughout a long document by utilizing the hierarchy. This includes detecting inconsistencies at each level and providing guidance that maintains continuity across sections. 
- DG3: 
Enable Trustworthy and Transparent AI Collaboration. Ensure that AI support is accurate, reliable, and controllable. This involves presenting AI suggestions transparently, allowing authors to review and revise outputs, and maintaining accountability for changes made with AI assistance. 
These goals underpin both the hierarchical editor and its AI features, ensuring that TreeWriter provides helpful and trustworthy support for long-form writing.
4 TreeWriter
Based on the design goals, we designed and implemented TreeWriter. TreeWriter’s interface is organized into three columns (See [Figure 2](#S4.F2)): the left column is a tree navigator where nodes can be reordered through drag-and-drop, the middle column displays document content, and the right column hosts the chat-based writing assistant and AI-powered editing buttons. The middle column supports two complementary views: a tree view for structural and conceptual editing, and a linear view for previewing the final document. These two views can be switched by the buttons at the top of the left column.
4.1 Tree View
In the tree view, the middle column displays the children of a specific parent node. Each node is shown as a card containing a title and editable content. Navigation controls at the bottom of each card enable the user to navigate to the parent, navigate to the node’s children, add a new child, or delete the current node. Nodes can also be reordered via drag-and-drop. When the user clicks a node, a blue dot will appear at the top-left corner of the node to show it is “selected”, which provides context to AI assistance.
This design supports a multi-level hierarchical representation of documents: parent nodes summarize their children, and children elaborate on their parent. Such hierarchical decomposition allows users to iteratively refine high-level ideas into detailed content while maintaining the conceptual structure behind the document.
In order to retain the outlines, TreeWriter does not directly output all the content in the nodes to the final document. Node content connects to the final document in two ways: (1) authors can add an export block at the end of a node’s content (See [Figure 5](#S4.F5)), which will be included in the final document, or (2) if no export block is specified, leaf-node content is exported by default. This flexible mechanism helps users distinguish between structural notes and publishable text, ensuring clarity for collaborators and AI assistance without cluttering the final output.
4.2 Linear View
The linear view displays a section of the final document by concatenating exported content from all nodes (See [Figure 4](#S4.F4)). Users can scroll through this view to inspect how the final text will appear, and use a toggle button at the top of the right column to switch between tree and linear views.
Within the linear view, each node supports a floating menu which appears when the user clicks. The menu has three buttons: (1) navigate to the corresponding node in the tree view, (2) display only the subtree of the clicked node for focused reading, and (3) toggle edit mode to show and allow the user to directly edit the whole node content, including the parts not exported.
4.3 Complementary Roles of the Two Views
In TreeWriter, the tree view serves as the primary interface for writing and organization, while the linear view supports holistic inspection of the evolving manuscript. By combining the tree view and the linear view, TreeWriter reduces cognitive load, preserves structural clarity while maintaining compatibility with traditional formats of documents.
4.4 AI-Powered Editing Buttons
It can be laborious for users to manually maintain the consistency of the hierarchical outlines in the tree. To assist users in building and maintaining the abstraction hierarchy (DG1, DG2), TreeWriter integrates several AI-powered editing buttons, which are displayed at the bottom of the right column. The editing buttons include:
- • 
Split into subsections: Breaks down the content of the selected node into several child nodes of it to improve readability and facilitate further elaboration on them. 
- • 
Generate outline from children: Replace the content of the selected node with a summary of the child nodes of it to create abstraction or maintain parent-child consistency. 
- • 
Generate paragraph: Adds an export block to the end of the selected node with a paragraph generated from the outlines in the block. 
Additionally, within the export block, there are two buttons (See [Figure 5](#S4.F5) (2-3)):
- • 
Generate paragraph: Generates a paragraph based on the outlines in the node. 
- • 
Generate outline: Generates an outline based on the exported paragraph in the node. 
When an editing button is clicked, the content and context of the node are sent to an LLM to generate the corresponding output. The LLM is prompted to preserve the existing content whenever possible (See [Section I.2](#A9.SS2) for detailed prompts). After the content is generated, a confirmation dialogue will appear, allowing users to review and edit the generated content before accepting it, reinforcing DG3.
4.5 Agentic writing assistant on Tree
In the right column of the interface, TreeWriter provides a chat interface for users to interact with the LLM-based writing assistant (See [Figure 6](#S4.F6)). The chat interface allows users to ask questions, seek suggestions, and discuss ideas with the assistant. The chat history is preserved unless the user clicks the reset button, enabling context-aware conversations that build upon previous interactions.
The writing assistant is constructed by assigning proper context and tools to an LLM-based agent.
The list of tools that are available to the agent can be found in [Table 2](#S4.T2), which includes making editing suggestions to the user, loading node content and searching nodes by keywords.
The context of the agent includes the title and content of the selected node and its parent. The titles and ID of the sibling and child nodes of the selected node are also presented in the prompt of the agent to enable a dynamic loading of their content based on their ID.
All this contextual information enables the writing assistant to generate editing suggestions that are not only locally fluent but also globally consistent with the surrounding nodes. The user can request localized edits targeting a single node—for example, asking the assistant to check whether a node’s content aligns with that of its parent, siblings, or children (DG2). The tree structure also supports efficient high-level modifications: after revising a high-level node, the user can instruct the assistant to update its child nodes accordingly, achieving high-level conceptual editing (DG1). Moreover, the user can direct the assistant to focus on a specific concept within the document, prompting it to locate related nodes through keyword search or structural traversal (e.g. beam search) and then make modification suggestions (DG1).
| Tool name | Description | 
|---|---|
| Load Node Content | Loads a node’s content into the context by its ID. | 
| Load Node Children | Loads the ID and title of the child nodes of a node into the context. | 
| Suggest New Title | Suggests a new title of a node for the user to review. | 
| Suggest New Content | Suggests a new version of the content of a node for the user to review. | 
| Suggest New Child | Suggests a new child to a certain node for the user to review. | 
| Search by Keyword | Searches for nodes that contain a given keyword from the whole tree. | 
4.6 Confirmation and Versioning
To uphold transparency and trust (DG3), all AI-generated editing suggestions undergo review through an interactive confirmation dialogue before being applied (See [Figure 5](#S4.F5)). The dialogue employs a two-column layout that displays the original text on the left and a detailed difference view highlighting proposed AI changes on the right, enabling authors to quickly understand what is going to be modified.
An optional edit mode empowers authors to modify AI-generated editing suggestions before acceptance; the difference view updates dynamically once edit mode is deactivated, showing the final changes relative to the original content. All accepted revisions are systematically archived with descriptive labels in a comprehensive version history, enabling easy restoration, side-by-side comparison, and safe experimentation without risk of data loss.
4.7 Implementation detail
We used TypeScript, React and Material UI 11
              1
              
              
              
              
              
              
              
            https://mui.com/ to develop the user interface. We used the TipTap 22
              2
              
              
              
              
              
              
              
            https://tiptap.dev/ framework for building the editor. To enable collaborative editing in TreeWriter, we integrated Yjs [Nicolaescu et al. (2015)](#bib.bib10), allowing multiple users to edit simultaneously. On the backend, we employed TypeScript and Express.js. The writing assistant is implemented by the Vercel AI SDK 33
              3
              
              
              
              
              
              
              
            https://ai-sdk.dev/ and uses GPT-5 [OpenAI (2025b)](#bib.bib28) from OpenAI as the backbone model. The AI-powered editing buttons utilize GPT-4.1 [OpenAI (2025a)](#bib.bib29) for quicker response to users.
5 Comparative Lab Study
We conducted a user study to evaluate the effectiveness of TreeWriter in supporting long-form AI co-writing compared to a baseline system. The study aims to answer the following research questions:
- RQ1: 
(Edit existing long document) How does TreeWriter, with its AI-assisted structure and writing assistance, help users edit and reorganize existing long-form documents? In particular, does the AI assistance help users work more efficiently and maintain a clearer sense of structure and consistency across sections compared to baseline tools? 
- RQ2: 
(Draft from ideas to document) How does TreeWriter support users in transitioning from brainstorming and outlining to drafting coherent prose? In particular, does it help users explore and organize ideas more effectively and perceive greater support from AI assistance compared to baseline tools? 
- RQ3: 
(Authorial control, transparency, and trust) Does TreeWriter increase authors’ perceived and behavioural control over AI-generated content, improve transparency of changes, and reduce verification effort and perceived risk of inaccuracies, resulting in outputs that better reflect the author’s intent? 
5.1 Participants and Procedure
We recruited 12 participants (P1-P12; 2 women, 10 men) through the mailing lists and Discord channels of student clubs at a research-focused Tier 1 university in North America. Detailed information about the participants can be found in [Appendix A](#A1).
The participants include: five undergraduate students, three master’s students, and four PhD students, with representation from a diverse set of disciplines (computer science, law, and chemistry).
All participants reported prior experience with co-writing using AI. Each study session lasted approximately 2.5 hours, and the participants received compensation of $50 CAD.
5.2 Study Design
Each study session consisted of two main tasks: Article Modification and Creative Writing. In the article modification task, the participant is provided with a 4,000-word article on AI’s implications for the world and is asked to complete six editing sub-tasks on it. In the creative writing task, the participant is given a topic on AI and is asked to write an 800-word essay. We adopted a within-subjects design, in which each participant completed the tasks using both TreeWriter and a control (Google Docs + Gemini).
The tasks were chosen to fit within the time constraints of each user study session and to hold real-world value. They were modelled after common university-level writing assignments, and the topics were selected to ensure that an average participant would have a moderate amount of familiarity with the subject matter.
The user study session was conducted as follows (detailed procedure can be found in [Appendix D](#A4)):
1. Introduction to the study, consent, and setup recording.
2. A random tool was set up and introduced through an introductory video.
3. The participants were then asked to complete the article modification task on an article, followed by the creative writing task on a topic. After each task, the participant filled out a post-task questionnaire. This sequence was designed to minimize the cognitive overhead associated with switching between editing and generative modes.
4. The participant then completed the same tasks on the other tool, article, and topic.
5.3 Control
We chose Google Docs with Gemini [Google (2025)](#bib.bib39), a widely adopted linear document editor that integrates AI functionalities as the baseline system (control group). Gemini offers a chatbot-style interface comparable to TreeWriter, leveraging the document as context to provide writing suggestions. It allows participants to insert AI-generated text directly into the document and to revise selected text through natural language instructions.
More details on this can be found here [Google Support (2025a)](#bib.bib24); [Google Support (2025b)](#bib.bib25).
5.4 Measures
In the post-task questionnaire, participants rated their agreement with seven statements following the article modification task and five statements following the creative writing task. All questions were rated on a 7-point Likert scale (1 = Strongly Disagree, 7 = Strongly Agree). For the article modification task, participants evaluated the helpfulness of AI features, the system’s support for breaking sections into subsections, control over edits, creating summaries from detailed content, expanding outline points into paragraphs, propagating conceptual changes, and obtaining a clear structural overview. For the creative writing task, participants assessed the helpfulness of AI features, support for building and refining document structure, assistance in exploring and developing initial ideas, effectiveness in expanding outline points into paragraphs, and overall productivity. Detailed questions can be found in [Appendix C](#A3).
To complement our custom questionnaire, we administered the Creativity Support Index (CSI) [Cherry and Latulipe (2014)](#bib.bib12) in both conditions. The CSI evaluates six dimensions: Exploration, Expressiveness, Immersion, Enjoyment, Results Worth Effort, and Collaboration. Because our tasks were single-author and non-collaborative, we omitted the Collaboration dimension.
Participants rated each dimension on a 10-point Likert scale, and we computed per-dimension scores and an overall CSI score following the published procedure. CSI provided a validated, tool-agnostic measure of perceived creativity support, spanning ideation and expression (Exploration, Expressiveness), engagement (Immersion, Enjoyment), and efficiency (Results Worth Effort).
After completing two tasks, we also administered a NASA-TLX questionnaire [Hart and Staveland (1988)](#bib.bib11) to assess cognitive load in both tasks under both conditions. This provides a standardized measure of mental demand, physical demand, temporal demand, performance, effort, and frustration associated with the writing tasks.
5.5 Results
5.5.1 How TreeWriter helps editing long documents (RQ1)
Quantitative results from Task 1 indicate that participants generally found both editors helpful for AI-assisted editing, with TreeWriter achieving consistently higher scores on most questionnaire items (See [Figure 7](#S5.F7)). TreeWriter outperformed Google Docs in ratings for AI helpfulness (6.33 vs. 4.83), breaking sections (6.08 vs. 4.42), controlling edits (5.0 vs. 3.75), creating summaries (6.33 vs. 5.83), expanding outlines (6.17 vs. 5.33), propagating changes (5.5 vs. 4.58), and providing a structural overview (5.92 vs. 5.17). These results suggest that TreeWriter offers a more effective AI-assisted editing experience, with higher ratings and less or similar variation across participants.
Qualitative feedback highlighted two main strengths. First, participants emphasized that TreeWriter’s hierarchical structure improved organization and navigation, particularly for managing large and complex documents. As one participant explained, “The hierarchical structure presents a more intuitive view compared to Google Docs, as a tree structure is more organized than just a linear structure” (P11). The response from another participant (P1) reinforced this advantage: “[TreeWriter is] easy to manage large intricate documents and easy to navigate - no need to keep scrolling.”
Second, participants appreciated that TreeWriter’s writing assistant could operate across multiple levels of granularity, supporting both local refinements and global restructuring. One participant noted, “The structural nodes allowed me to control the scope and granularity of changes wanted.” Another highlighted the global utility: “The overall AI Assistant is smart enough to look over the tree for all prompts, allowing both granular and coarse editing together.” Together, these features enabled participants to not only polish sentences but also reshape sections and maintain coherence across the document.
During the study, we also observed a strong tendency for participants to rely on the writing assistant to complete tasks without manually navigating the document. The tendency is observed in both TreeWriter and the control system. A common strategy was to use a search to locate a section, then delegate most of the editing to the writing assistant. In tasks without a clear edit location, participants often prompted the assistant to search the tree itself; for instance, one participant (P9) directly instructed the writing assistant to scan from the root node, which successfully identified the correct location without requiring manual navigation. This demonstrates how our work effectively leverages the tree structure and node-level outlines to target edits accurately.
However, TreeWriter also presented drawbacks. While many praised the tree view, some participants found it overly complex for short documents and unfamiliar compared to Google Docs’ linear interface. As one participant put it, “The hierarchical organization is too complex when the total text document is small, and I need to keep clicking to expand” (P1). Another remarked, “TreeWriter’s interface requires extra time to learn and may feel less intuitive at first” (P5). In addition, a few participants (n=2) noted occasional AI hallucinations, which undermined trust in the automation.
5.5.2 How TreeWriter helps draft new documents (RQ2)
TreeWriter was frequently described as effective for initiating new writing projects, helping participants break down ideas, create outlines, and structure documents before drafting. Participants emphasized its utility for early-stage writing: “It was quicker and easier to draft up a basic outline,” and “This makes organizing the section and subsections easy before writing any text.” Others highlighted its value for larger texts, noting that it helped them “organize the sections as I developed my writing ideas further.”
At the same time, participants reported challenges with AI-generated text, citing hallucinations, redundancy, and wrong word counts. As one participant remarked, “The AI may hallucinate the ideas presented… for example, I was talking about plagiarism, but TreeWriter’s version reframed it as cheating” (P12). Such issues might limit trust in the system despite its structural benefits. However, it is worth pointing out that the participant was able to quickly identify such an inconsistency when using TreeWriter, which might, in fact, prevent such an inconsistency from being carried to the later stage.
Quantitative results aligned with these perceptions. In the Creativity Support Index (CSI), TreeWriter outperformed Google Docs across nearly all dimensions, with gains in creativity, enjoyment, and idea tracking (See [Figure 9](#S5.F9)). Usefulness ratings showed similar patterns: TreeWriter was considered to have more helpful AI and was more helpful for building structure, expanding paragraphs, and presented a significant advantage in exploring and developing ideas (See [Figure 8](#S5.F8)).
Overall, TreeWriter provided more consistent and reliable support for drafting new documents, particularly in outlining and idea development, though concerns remain about the reliability of AI-generated content.
5.5.3 How TreeWriter helps the user gain control of the generated document (RQ3)
TreeWriter’s fine-grained, node-based editing offered observability that participants valued, especially in comparison to the baseline editor. Several participants reported frustration with the baseline’s insertion mechanics, where AI-generated content was sometimes inserted at incorrect locations or with formatting errors, such as entire paragraphs being promoted to headings. A participant (P9) directly asks, “Can I use an external diff tool?” when using the baseline.
In contrast, TreeWriter’s explicit scope for AI intervention, confined to tree nodes, helped participants review and manage AI edits more deliberately. One participant (P10) reflected, “The highlighted changes helped me visually compare against different versions, helping me reduce the time and efforts needed to make the needed edits,” summarizing a general feeling of increased control (See [Figure 7](#S5.F7)).
Nonetheless, TreeWriter did not alleviate a common tendency among participants to confirm AI suggestions with minimal scrutiny, which is also reported in [Khurana et al. (2024)](#bib.bib40). Despite the presence of confirmation dialogues before applying changes, many participants noted that they often accepted suggestions without close inspection, highlighting an ongoing challenge in AI-assisted writing interfaces regarding oversight and critical review.
6 Study 2: Field Deployment Study
To evaluate TreeWriter in real-world scenarios, we recruited eight participants (L1–L8; see [Appendix A](#A1) for details). Two participants were PhD students in Computer Science, one was a PhD student in Chemistry, one was a Postdoctoral researcher in Computer Science, and the remaining four were Postdoctoral researchers in Chemistry. While we only report their primary fields to preserve anonymity, many conduct research across a different combination of subfields including quantum computing, autonomous discovery, and cheminformatics, making a diverse range of academic perspectives. The eight participants used the system for ideating and drafting a 25,000-word review paper and two research grants (1,900 and 2,500 words) over a two-month period in a collaborative environment.
To match the functionality of common collaborative tools such as GitHub and Google Docs, we implemented inline comments and an integrated issue-tracking system, allowing participants to assign writing tasks to specific nodes and collaborators within the document trees.
Two authors of this work are also involved in the collaborative writing, but they are not counted as participants.
In the study, the participants are not accessible to the writing assistant, and the AI features they use are the AI editing buttons.
After the study, the participants are asked to fill out a feedback form with Likert-scale questions and open-ended interview questions. The detailed questions and results can be found in [Appendix H](#A8).
6.1 Results
6.1.1 Finding 1: Hierarchical Organization Supports Collaboration
We found that the hierarchical structure helped manage the complexity of collaborative writing. Several participants (n=4) highlighted the ease of delegation: “The subsections can be easily assigned to different collaborators, although this can also be achieved with sectioning in Word.” The result of Likert-scale questions corroborates this point. The question “The tree structure makes it easy to divide writing tasks and assign responsibility for different sections to team members” received the highest score among the ratings (M=6.5). Some participants (n=2) noted that the tree structure helps them focus on their assigned section. L5 notes that “When working collaboratively, many people can work independently on their assigned sections without interfering with the work of other people.” L1 remarked that the approach mirrors existing organizational logic: “I think company roles would fit here nicely, as they tend to have a tree-like structure.”
6.1.2 Finding 2: AI Integration Facilitates Drafting but Raises Quality Concerns
TreeWriter’s integration with LLMs was seen as valuable for brainstorming and early drafting. Participants appreciated that they could “generate text from a set of bullet points” or receive “AI suggestions directly in the text,” describing this as complementary to their existing drafting styles. For instance, L2 noted: “It’s nice because it complements my original drafting style — draft in bullet points first before converting to paragraphs.” Yet concerns emerged around the quality and usability of AI-generated prose. For example, L2 observed that the paragraphs “read fine at first glance but upon closer scrutiny [were] overly verbose with lots of repetitive ideas.” At the same time, L1 described “writing redundancies when writing parent node summary, and then child node text.” The lack of clear differentiation between human and AI-generated content further complicated collaboration: “It’s kind of hard to distinguish between human-written content and AI-generated content if the section is not written by me” (L2).
6.1.3 Finding 3: Limited Integration Remains a Barrier
The main limitation of TreeWriter reported by deployment study participants was its integration with existing workflows. Although TreeWriter provided value during the drafting stage, its limited integration with established tools hindered adoption for later stages of writing. Participants noted that “the content has to be exported to a traditional tool in the end, like Word or LaTeX, to comply with journal guidelines,” which introduced extra steps into the workflow. Technical writing was particularly affected: “In my work, I use a lot of equations and reference equations using LaTeX, [but] TreeWriter had the disadvantage that it was harder to do these label-reference usages.” Others pointed to missing features such as figure placement and reference management: “No compatibility with reference management software like Zotero,” and “No method to have figure captions that follow their figure around.” Despite these barriers, participants saw potential if interoperability were improved. As one remarked, “It’s a really interesting idea that can help us design hierarchical plans in a collaborative manner, using AI — which is highly applicable in many fields of knowledge.”
7 Discussion and Design Recommendations
7.1 Separating Content and Ideas to Enable New Interaction
TreeWriter provides a range of potential benefits by separating a document’s final content from its underlying idea structure. For example, non-native English speakers can draft ideas in their preferred language and leverage TreeWriter to produce coherent English prose, lowering linguistic barriers in document writing. Its hierarchical navigation also enhances accessibility: screen reader users can explore documents at different levels of granularity, reducing cognitive effort when engaging with long or complex texts, while making the content more accessible [Lee et al. (2020)](#bib.bib55). Beyond individual use cases, the tree structure facilitates cross-domain knowledge sharing through reusable structural patterns or adaptable templates that capture high-level ideas [Gentner (1983)](#bib.bib56). Moreover, this representation supports more structured collaboration and feedback, allowing reviewers to write comments directly on specific nodes, which provides hierarchy, enables precise, context-aware suggestions, and simplifies revision tracking.
7.2 Enhancing Human-AI Collaboration in Long-Form Writing
Our study suggests that tree-structured representations can help users draft and edit documents more efficiently, and participants appreciate TreeWriter as a more helpful writing assistant. However, LLMs still face limitations when handling long-form documents. Although these models are designed to process extensive contexts, their performance often deteriorates as input length increases [Liu et al. (2023)](#bib.bib16); [Li et al. (2024b)](#bib.bib17); [Li et al. (2023)](#bib.bib18). Similar challenges arise in agentic systems, where long tool lists or extended action histories can significantly reduce reliability [Yao et al. (2024)](#bib.bib21); [Wang et al. (2024)](#bib.bib23); [Barres et al. (2025)](#bib.bib22). To address these issues, graph-based [Edge et al. (2024)](#bib.bib34); [Li et al. (2024a)](#bib.bib36) and tree-based [Sarthi et al. (2024)](#bib.bib20); [Chen et al. (2023)](#bib.bib19); [Rezazadeh et al. (2025)](#bib.bib35); [Cao et al. (2025)](#bib.bib57) memory structures have been proposed for LLM-based agents.
For example, GraphReader [Li et al. (2024a)](#bib.bib36) transforms long text into a graph for an agent to explore.
In Raptor [Sarthi et al. (2024)](#bib.bib20), the authors proved that a hierarchical structure can also help LLMs understand long text better.
TreeWriter applies these insights to human-AI writing collaboration. Its node-based tree structure lets users organize ideas hierarchically, a format that LLMs can reason with more effectively. This design supports flexible collaboration: users can delegate detailed writing tasks to the AI and focus on high-level planning, or the AI can guide users in developing the tree structure as a “writing director.” By aligning the document’s conceptual structure with the writing process, TreeWriter not only helps users manage long-form content but also fosters a more interactive and productive human-AI partnership.
7.3 Ethical Use of AI in Writing: From Human Originality to AI Interpretability
As AI systems become increasingly capable of generating complex, coherent texts, the ethical foundations of authorship and originality in writing are being re-evaluated [Fritz (2025)](#bib.bib47). Traditionally, ethical writing has emphasized human originality. However, when AI begins to contribute to reasoning and composition meaningfully, the ethical focus must expand [Mittelstadt (2021)](#bib.bib48): human originality remains valuable, it also becomes important that the contributions by AI are interpretable and accountable [AI (2023)](#bib.bib49); [Siddiqui et al. (2025a)](#bib.bib51); [Reza et al. (2025)](#bib.bib38); [Ramachandram et al. (2025)](#bib.bib62). As AI models gain generative autonomy, authors can no longer reliably trace how specific ideas or reasoning paths emerge [Turpin et al. (2023)](#bib.bib50). Without visibility into the underlying conceptual structure, authors risk losing epistemic control, raising concerns about accountability, trustworthiness, and alignment with human intentions—factors that are especially critical in domain-specific contexts [Ennab and Mcheick (2022)](#bib.bib52); [Anakok et al. (2025)](#bib.bib53); [Fan et al. (2021)](#bib.bib54). The ethics of AI-assisted writing thus evolves toward supporting transparency: the ability to understand, evaluate, and guide the reasoning embedded in AI-generated text[Khalifa and Albadawy (2024)](#bib.bib61).
TreeWriter contributes to the solution of this emerging ethical challenge by externalizing the conceptual structure of writing. Its hierarchical tree representation allows both humans and AI to operate within an explicit framework for abstraction, revealing the high-level ideas that underlie the text. By making the underlying document structure explicit, TreeWriter allows authors to see how AI-generated content connects to higher-level ideas and intentions. This visibility helps users identify where AI reasoning may deviate from their goals, give focused feedback on specific sections, and ensure that AI contributions remain consistent with the document’s conceptual design. In doing so, it not only preserves authorial control but also paves the way for ethically integrating fully automated AI researchers and writers into the academic ecosystem, where interpretability and accountability must remain central values [Bano et al. (2023)](#bib.bib59); [Resnik and Hosseini (2024)](#bib.bib60); [Khalifa and Albadawy (2024)](#bib.bib61).
7.4 Limitations of the studies
Both the formative and comparative user studies in this work were limited in scope. The formative study involved only six participants, while the comparative lab study included 12 students from a single university. Although participants represented a range of disciplines, the small sample sizes and the predominance of student participants limit the generalizability of the findings to broader professional contexts. The limited number of participants also prevents us from obtaining more statistically significant results. Furthermore, the study tasks were constrained to fit within a two-hour session, which may have encouraged participants to prioritize task completion over naturalistic writing behaviours. The subsequent field deployment study helped mitigate this issue by observing use in more realistic settings. However, this deployment was still guided to some extent by the authors, which may have potentially influenced adoption and usage patterns. Future work should involve more independent deployments to better capture authentic user behaviours and long-term engagement without expert intervention.
8 Conclusion
This work introduces TreeWriter, an AI-assisted writing system designed to support long-form writing through a hierarchical structure. By integrating LLMs with a tree-based document structure, TreeWriter enables authors to create, navigate through and edit multiple levels of abstraction—connecting ideas, outlines, and prose within a unified interface. Our evaluation, combining controlled in-lab experiments and field deployments, demonstrates that hierarchical document organization combined with AI assistance can effectively support the challenges of long-form writing. Beyond TreeWriter itself, this work highlights the importance of designing AI writing tools that externalize and operate upon a document’s conceptual structure, enabling writers to manage complexity through progressive abstraction rather than linear expansion. We further conclude that the future of AI-assisted writing lies not only in automating tasks but in amplifying users’ understanding of complex documents.
Acknowledgment
The authors would like to acknowledge valuable discussions with Varinia Bernales. A.A.-G. thanks Anders G. Frøseth, for his generous support. A.A.-G. also acknowledge the generous support of Natural Resources Canada and the Canada 150 Research Chairs program. This research is part of the University of Toronto’s Acceleration Consortium, which receives funding from the Canada First Research Excellence Fund (CFREF) via CFREF-2022-00042.
References
- 
Artificial intelligence risk management framework (ai rmf 1.0).
URL: https://nvlpubs. nist. gov/nistpubs/ai/nist. ai, pp. 100–1.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
Interpretability of graph neural networks to assess effects of global change drivers on ecological networks.
arXiv preprint arXiv:2503.15107.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
System card: claude opus 4 & claude sonnet 4.
Technical report
External Links: [Link](https://www-cdn.anthropic.com/4263b940cabb546aa0e3283f35b686f4f3b2ff47.pdf)Cited by:[§1](#S1.p2.1).
- 
Investigating responsible ai for scientific research: an empirical study.
External Links: 2312.09561,
[Link](https://arxiv.org/abs/2312.09561)Cited by:[§7.3](#S7.SS3.p2.1).
- 
-Bench: evaluating conversational agents in a dual-control environment.
Preprint at arXiv.
Note: https://doi.org/10.48550/arXiv.2506.07982
Cited by: [§7.2](#S7.SS2.p1.1).
- 
Automating quantum computing laboratory experiments with an agent-based ai framework.
Patterns.
Cited by: [§7.2](#S7.SS2.p1.1).
- 
Help me write a poem: instruction tuning as a vehicle for collaborative poetry writing.
In Proceedings of the 2022 Conference on Empirical Methods in Natural Language Processing,  Y. Goldberg, Z. Kozareva, and Y. Zhang (Eds.),
Abu Dhabi, United Arab Emirates, pp. 6848–6863.
External Links: [Link](https://aclanthology.org/2022.emnlp-main.460/),[Document](https://dx.doi.org/10.18653/v1/2022.emnlp-main.460)Cited by:[§1](#S1.p2.1),[§2.2.1](#S2.SS2.SSS1.p1.1),[§2.2](#S2.SS2.p1.1).
- 
Walking down the memory maze: beyond context limit through interactive reading.
External Links: 2310.05029,
[Link](https://arxiv.org/abs/2310.05029)Cited by:[§7.2](#S7.SS2.p1.1).
- 
Quantifying the creativity support of digital tools through the creativity support index.
ACM Transactions on Computer-Human Interaction (TOCHI) 21 (4), pp. 1–25.
Cited by: [Figure 9](#S5.F9),[Figure 9](#S5.F9.4),[§5.4](#S5.SS4.p2.1).
- 
Gemini 2.5: pushing the frontier with advanced reasoning, multimodality, long context, and next generation agentic capabilities.
arXiv preprint arXiv:2507.06261.
Cited by: [§1](#S1.p2.1).
- 
Write between the lines: electronic outlining and the organization of text ideas.
Computers in Human Behavior 28 (6), pp. 2107–2116.
External Links: ISSN 0747-5632,
[Document](https://dx.doi.org/https%3A//doi.org/10.1016/j.chb.2012.06.015),[Link](https://www.sciencedirect.com/science/article/pii/S0747563212001653)Cited by:[§2.3](#S2.SS3.p1.1).
- 
From local to global: a graph rag approach to query-focused summarization.
ArXiv abs/2404.16130.
External Links: [Link](https://api.semanticscholar.org/CorpusID:269363075)Cited by:[§7.2](#S7.SS2.p1.1).
- 
Designing an interpretability-based model to explain the artificial intelligence algorithms in healthcare.
Diagnostics 12 (7), pp. 1557.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
Analyzing revision.
College Composition and Communication 32 (4), pp. 400–414.
External Links: ISSN 0010096X,
[Link](http://www.jstor.org/stable/356602)Cited by:[§2.1](#S2.SS1.p1.1).
- 
On interpretability of artificial neural networks: a survey.
IEEE Transactions on Radiation and Plasma Medical Sciences 5 (6), pp. 741–760.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
The cognition of discovery: defining a rhetorical problem.
College Composition and Communication 31 (1), pp. 21–32.
External Links: ISSN 0010096X,
[Link](http://www.jstor.org/stable/356630)Cited by:[§2.1](#S2.SS1.p1.1).
- 
A cognitive process theory of writing.
College Composition and Communication 32 (4), pp. 365–387.
External Links: ISSN 0010096X,
[Link](http://www.jstor.org/stable/356600)Cited by:[§2.1](#S2.SS1.p1.1).
- 
Understanding authorship in artificial intelligence-assisted works.
Journal of Intellectual Property Law and Practice, pp. jpae119.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
Structure-mapping: a theoretical framework for analogy.
Cognitive science 7 (2), pp. 155–170.
Cited by: [§7.1](#S7.SS1.p1.1).
- 
Collaborate with gemini in google docs (workspace labs).
Note: [https://support.google.com/docs/answer/14206696?hl=en](https://support.google.com/docs/answer/14206696?hl=en)Accessed: 2025-10-05 Cited by:[§5.3](#S5.SS3.p1.1).
- 
Write with gemini in google docs.
Note: [https://support.google.com/docs/answer/13951448?hl=en](https://support.google.com/docs/answer/13951448?hl=en)Accessed: 2025-10-05 Cited by:[§5.3](#S5.SS3.p1.1).
- 
Google docs.
Note: [https://docs.google.com](https://docs.google.com)Accessed: 2025-10-08 Cited by:[§1](#S1.p5.1),[§5.3](#S5.SS3.p1.1).
- 
DeepSeek-r1 incentivizes reasoning in llms through reinforcement learning.
Nature 645 (8081), pp. 633–638.
Cited by: [§1](#S1.p2.1).
- 
Overleaf.
 GitHub.
Note: [https://github.com/overleaf/overleaf](https://github.com/overleaf/overleaf)Cited by:[§2.3](#S2.SS3.p2.1).
- 
Development of nasa-tlx (task load index): results of empirical and theoretical research.
In Advances in psychology,
Vol. 52, pp. 139–183.
Cited by: [§5.4](#S5.SS4.p3.1).
- 
Creative writing with an ai-powered writing assistant: perspectives from professional writers.
ArXiv abs/2211.05030.
External Links: [Link](https://api.semanticscholar.org/CorpusID:253420678)Cited by:[§2.2.1](#S2.SS2.SSS1.p2.1).
- 
A model of working memory in writing.
In The Science of Writing: Theories, Methods, Individual Differences, and Applications,  C. M. Levy and S. Ransdell (Eds.),
pp. 57–71.
Cited by: [§1](#S1.p1.1),[§2.1](#S2.SS1.p1.1).
- 
Using artificial intelligence in academic writing and research: an essential productivity tool.
Computer Methods and Programs in Biomedicine Update 5, pp. 100145.
External Links: ISSN 2666-9900,
[Document](https://dx.doi.org/https%3A//doi.org/10.1016/j.cmpbup.2024.100145),[Link](https://www.sciencedirect.com/science/article/pii/S2666990024000120)Cited by:[§7.3](#S7.SS3.p1.1),[§7.3](#S7.SS3.p2.1).
- 
Why and when llm-based assistants can go wrong: investigating the effectiveness of prompt-based interactions for software help-seeking.
In Proceedings of the 29th International Conference on Intelligent User Interfaces,
pp. 288–303.
Cited by: [§2.1](#S2.SS1.p2.1),[§5.5.3](#S5.SS5.SSS3.p2.1).
- 
The effects of discussion and persuasion writing goals on reasoning, cognitive load, and learning.
Alberta Journal of Educational Research 61, pp. 40–64.
Cited by: [§2.3](#S2.SS3.p1.1).
- 
ITOC: enabling efficient non-visual interaction with long web documents.
In 2020 IEEE International Conference on Systems, Man, and Cybernetics (SMC),
pp. 3799–3806.
Cited by: [§7.1](#S7.SS1.p1.1).
- 
How long can context length of open-source llms truly promise?.
In NeurIPS 2023 Workshop on Instruction Tuning and Instruction Following,
Cited by: [§7.2](#S7.SS2.p1.1).
- 
GraphReader: building graph-based agent to enhance long-context abilities of large language models.
In Findings of the Association for Computational Linguistics: EMNLP 2024,  Y. Al-Onaizan, M. Bansal, and Y. Chen (Eds.),
Miami, Florida, USA, pp. 12758–12786.
External Links: [Link](https://aclanthology.org/2024.findings-emnlp.746/),[Document](https://dx.doi.org/10.18653/v1/2024.findings-emnlp.746)Cited by:[§7.2](#S7.SS2.p1.1).
- 
Long-context llms struggle with long in-context learning.
Preprint at arXiv.
Note: https://doi.org/10.48550/arXiv.2404.02060
Cited by: [§7.2](#S7.SS2.p1.1).
- 
Effects of planning strategies on writing dynamics and final texts.
Acta Psychologica 188, pp. 97–109.
External Links: ISSN 0001-6918,
[Document](https://dx.doi.org/https%3A//doi.org/10.1016/j.actpsy.2018.06.001),[Link](https://www.sciencedirect.com/science/article/pii/S0001691818300672)Cited by:[§2.3](#S2.SS3.p1.1).
- 
Scrivener
Note: Computer software
External Links: [Link](https://www.literatureandlatte.com/scrivener)Cited by:[§2.3](#S2.SS3.p2.1).
- 
Lost in the middle: how language models use long contexts.
Preprint at arXiv.
Note: https://doi.org/10.48550/arXiv.2307.03172
Cited by: [§7.2](#S7.SS2.p1.1).
- 
Textoshop: interactions inspired by drawing software to facilitate text editing.
In Proceedings of the 2025 CHI Conference on Human Factors in Computing Systems,
pp. 1–14.
Cited by: [§2.2.1](#S2.SS2.SSS1.p1.1),[§2.2](#S2.SS2.p1.1),[Table 1](#S2.T1.3.2.4).
- 
Interpretability and transparency in artificial intelligence.
The Oxford handbook of digital ethics, pp. 378–410.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
Yjs: a framework for near real-time p2p shared editing on arbitrary data types.
In International Conference on Web Engineering,
pp. 675–678.
Cited by: [§4.7](#S4.SS7.p1.1).
- 
Writing and working memory : A summary of theories and of findings.
In Writing: A mosaic of new perspectives,  E. L. Grigorenko, E. Mambrino, and D. D. Preiss (Eds.),
External Links: [Link](https://shs.hal.science/halshs-01367810)Cited by:[§2.1](#S2.SS1.p1.1).
- 
Introducing gpt-4.1 in the api.
Note: Accessed: 2025-10-02
External Links: [Link](https://openai.com/index/gpt-4-1/)Cited by:[§1](#S1.p2.1),[§4.7](#S4.SS7.p1.1).
- 
Introducing gpt-5.
Note: Accessed: 2025-10-02
External Links: [Link](https://openai.com/index/introducing-gpt-5/)Cited by:[§1](#S1.p2.1),[§4.7](#S4.SS7.p1.1).
- 
Transparent ai: the case for interpretability and explainability.
External Links: 2507.23535,
[Link](https://arxiv.org/abs/2507.23535)Cited by:[§7.3](#S7.SS3.p1.1).
- 
The ethics of using artificial intelligence in scientific research: new guidance needed for a new tool.
AI and Ethics 5 (2), pp. 1499–1521.
External Links: ISSN 2730-5961,
[Link](http://dx.doi.org/10.1007/s43681-024-00493-8),[Document](https://dx.doi.org/10.1007/s43681-024-00493-8)Cited by:[§7.3](#S7.SS3.p2.1).
- 
ABScribe: rapid exploration & organization of multiple writing variations in human-ai co-writing tasks using large language models.
In Proceedings of the 2024 CHI Conference on Human Factors in Computing Systems,
CHI ’24, New York, NY, USA.
External Links: ISBN 9798400703300,
[Link](https://doi.org/10.1145/3613904.3641899),[Document](https://dx.doi.org/10.1145/3613904.3641899)Cited by:[§1](#S1.p2.1),[§2.2.1](#S2.SS2.SSS1.p1.1),[§2.2](#S2.SS2.p1.1).
- 
Co-writing with ai, on human terms: aligning research with user demands across the writing process.
arXiv preprint arXiv:2504.12488.
Cited by: [§1](#S1.p2.1),[§2.2.1](#S2.SS2.SSS1.p2.1),[§2.2](#S2.SS2.p1.1),[§7.3](#S7.SS3.p1.1).
- 
From isolated conversations to hierarchical schemas: dynamic tree memory representation for LLMs.
In The Thirteenth International Conference on Learning Representations,
External Links: [Link](https://openreview.net/forum?id=moXtEmCleY)Cited by:[§7.2](#S7.SS2.p1.1).
- 
RAPTOR: recursive abstractive processing for tree-organized retrieval.
In The Twelfth International Conference on Learning Representations,
External Links: [Link](https://openreview.net/forum?id=GN921JHCRw)Cited by:[§7.2](#S7.SS2.p1.1).
- 
DraftMarks: enhancing transparency in human-ai co-writing through interactive skeuomorphic process traces.
arXiv preprint arXiv:2509.23505.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
Script&Shift: a layered interface paradigm for integrating content development and rhetorical strategy with llm writing assistants.
In Proceedings of the 2025 CHI Conference on Human Factors in Computing Systems,
pp. 1–19.
Cited by: [§1](#S1.p2.1),[§2.2.2](#S2.SS2.SSS2.p1.1),[§2.2](#S2.SS2.p1.1),[Table 1](#S2.T1.3.2.5).
- 
Effects of electronic outlining on students’ argumentative writing performance.
J. Comp. Assisted Learning 27, pp. 557–574.
External Links: [Document](https://dx.doi.org/10.1111/j.1365-2729.2011.00418.x)Cited by:[§2.3](#S2.SS3.p1.1).
- 
Revision strategies of student writers and experienced adult writers.
College Composition and Communication 31 (4), pp. 378–388.
External Links: ISSN 0010096X,
[Link](http://www.jstor.org/stable/356588)Cited by:[§2.1](#S2.SS1.p1.1).
- 
Luminate: structured generation and exploration of design space with large language models for human-ai co-creation.
In Proceedings of the 2024 CHI Conference on Human Factors in Computing Systems,
CHI ’24, New York, NY, USA.
External Links: ISBN 9798400703300,
[Link](https://doi.org/10.1145/3613904.3642400),[Document](https://dx.doi.org/10.1145/3613904.3642400)Cited by:[§1](#S1.p2.1),[§2.2.2](#S2.SS2.SSS2.p1.1),[§2.2](#S2.SS2.p1.1),[Table 1](#S2.T1.3.2.3).
- 
Language models don’t always say what they think: unfaithful explanations in chain-of-thought prompting.
Advances in Neural Information Processing Systems 36, pp. 74952–74965.
Cited by: [§7.3](#S7.SS3.p1.1).
- 
AppBench: planning of multiple apis from various apps for complex user instruction.
Preprint at arXiv.
Note: https://doi.org/10.48550/arXiv.2410.19743
Cited by: [§7.2](#S7.SS2.p1.1).
- 
Qwen3 technical report.
arXiv preprint arXiv:2505.09388.
Cited by: [§1](#S1.p2.1).
- 
-Bench: a benchmark for tool-agent-user interaction in real-world domains.
Preprint at arXiv.
Note: https://doi.org/10.48550/arXiv.2406.12045
Cited by: [§7.2](#S7.SS2.p1.1).
- 
GhostWriter: augmenting collaborative human-ai writing experiences through personalization and agency.
ArXiv abs/2402.08855.
External Links: [Link](https://api.semanticscholar.org/CorpusID:267658049)Cited by:[§1](#S1.p2.1),[§2.2.1](#S2.SS2.SSS1.p1.1),[§2.2](#S2.SS2.p1.1).
- 
Wordcraft: story writing with large language models.
In Proceedings of the 27th International Conference on Intelligent User Interfaces,
IUI ’22, New York, NY, USA, pp. 841–852.
External Links: ISBN 9781450391443,
[Link](https://doi.org/10.1145/3490099.3511105),[Document](https://dx.doi.org/10.1145/3490099.3511105)Cited by:[§1](#S1.p2.1),[§2.2.1](#S2.SS2.SSS1.p1.1),[§2.2](#S2.SS2.p1.1),[Table 1](#S2.T1.3.2.2).
- 
VISAR: a human-ai argumentative writing assistant with visual programming and rapid draft prototyping.
In Proceedings of the 36th Annual ACM Symposium on User Interface Software and Technology,
UIST ’23, New York, NY, USA.
External Links: ISBN 9798400701320,
[Link](https://doi.org/10.1145/3586183.3606800),[Document](https://dx.doi.org/10.1145/3586183.3606800)Cited by:[§1](#S1.p2.1),[§2.2.2](#S2.SS2.SSS2.p1.1),[§2.2](#S2.SS2.p1.1),[Table 1](#S2.T1.3.2.6).
- 
TreeReader: a hierarchical academic paper reader powered by language models.
arXiv preprint arXiv:2507.18945.
Cited by: [§1](#S1.p2.1).
Appendix A Participants of studies
The following tables shows the information of the participants in the formative ([Table 3](#A1.T3)), comparative ([Table 4](#A1.T4)) and deployment study ([Table 5](#A1.T5)) in this work. We note there is no overlap among the participants of the studies.
| ID | Position | Field | 
|---|---|---|
| F1 | PhD student | Physics | 
| F2 | Postdoctoral researcher | Chemistry | 
| F3 | PhD student | Bioinformatics | 
| F4 | PhD student | Physics | 
| F5 | Postdoctoral researcher | Computer Science | 
| F6 | PhD student | Architecture | 
| ID | Position | Field | 
|---|---|---|
| P1 | Master’s student | Computer Science | 
| P2 | PhD student | Computer Science | 
| P3 | Undergraduate | Computer Science | 
| P4 | Undergraduate | Computer Science | 
| P5 | PhD student | Chemical Engineering | 
| P6 | Undergraduate | Computer Science | 
| P7 | Undergraduate | East Asia Study | 
| P8 | JD student | Law | 
| P9 | Master’s student | Computer Science | 
| P10 | PhD student | Computer Science | 
| P11 | Master’s student | Computer Science | 
| P12 | Undergraduate | Computer Science | 
| ID | Position | Field | 
|---|---|---|
| L1 | PhD student | Computer Science | 
| L2 | Postdoctoral researcher | Chemistry | 
| L3 | Postdoctoral researcher | Chemistry | 
| L4 | Postdoctoral researcher | Computer Science | 
| L5 | Postdoctoral researcher | Chemistry | 
| L6 | PhD student | Chemistry | 
| L7 | Postdoctoral researcher | Chemistry | 
| L8 | PhD student | Computer Science | 
Appendix B Questions in the formative study
Interview questions
The participants of the formative study is required to express their ideas on the following interview questions.
Background and Existing Practices
- • 
Describe your typical process when working on a long document (e.g., a grant proposal). 
- • 
What do you find most challenging about writing or organizing long documents? 
- • 
What features do you wish writing tools provided to better support long or complex documents? 
Perceptions of AI in Writing
- • 
Have you used AI tools for writing tasks (e.g., drafting, summarizing, rewriting)? 
- • 
How did those AI tools impact your workflow? 
- • 
What would responsible AI support in collaborative writing look like to you? 
Likert-scale questions
After the interview questions, the participants are also required to answer the following Likert-scale questions (5 points).
Background and Existing Practices
- • 
Writing long documents such as grants or papers is often frustrating. 
- • 
I often lose track of the overall structure when working on long documents. 
- • 
Existing tools (e.g., Google Docs, Overleaf) support organizing complex documents well. 
- • 
Navigating large documents with many sections and collaborators is difficult. 
- • 
Commented-out or outdated content makes it harder to stay focused or navigate. 
Perception of AI in Writing
- • 
I am comfortable using AI tools to assist with my writing. 
- • 
I would find it helpful if AI could suggest how to structure my content at a high level. 
- • 
I would trust AI to draft parts of my document based on my notes or instructions. 
- • 
AI-generated summaries of sections would help me stay organized and write better. 
- • 
I would feel more comfortable using AI if I could control which parts of the document it accesses. 
Appendix C Post-task questions in study 1
After the article modification task, the user is asked to answer the following Likert-scale questions (7 points).
- • 
I could easily obtain a clear overview of the document’s structure. 
- • 
Expanding outline points into paragraphs was easy. 
- • 
Breaking a long section into well-structured subsections was easy. 
- • 
Creating a summary from detailed content was easy. 
- • 
Propagating a key conceptual change consistently across a section was easy. 
- • 
The AI features were helpful and effective in assisting my writing tasks. 
- • 
I felt in full control over the edits and final content of the document. 
After the creative writing task, the user is asked to answer the following Likert-scale questions (7 points).
- • 
The tool was effective for exploring and developing my initial ideas for the essay. 
- • 
The tool made it easy to build and refine the essay’s structure as my ideas evolved. 
- • 
It was straightforward to expand outline points into detailed paragraphs. 
- • 
The AI features were helpful and effective in assisting my writing tasks. 
- • 
I felt more productive and efficient in writing my essay using this tool. 
Appendix D Experiment procedure of study 1
Each user study session is split into two blocks. Each block contains two writing tasks to be completed by the user with either TreeWriter or the baseline editor. The order of tasks is randomized into four groups. Each user is randomly assigned a group before the start of the session in an effort to mitigate the impact of task ordering on experimentation results.
| Group | Activity 1 | Activity 2 | Activity 3 | Activity 4 | 
|---|---|---|---|---|
| 1 | TreeWriter + Article 1 | TreeWriter + Topic 1 | Baseline + Article 2 | Baseline + Topic 2 | 
| 2 | TreeWriter + Article 2 | TreeWriter + Topic 2 | Baseline + Article 1 | Baseline + Topic 1 | 
| 3 | Baseline + Article 1 | Baseline + Topic 1 | TreeWriter + Article 2 | TreeWriter + Topic 2 | 
| 4 | Baseline + Article 2 | Baseline + Topic 2 | TreeWriter + Article 1 | TreeWriter + Topic 1 | 
The order of the tool block was counterbalanced between participants. Within each tool block, Task 1 was always conducted before Task 2 to minimize cognitive overhead from switching between editing and generative modes. To mitigate learning and carryover, we counterbalanced content: participants edited Article 1 (A1) in one tool block and Article 2 (A2) in the other, and they responded to different but matched prompts for the essays across the two blocks.
Appendix E Tasks for article modification
The modification tasks use in the Task 1 are listed in [Table 7](#A5.T7). Users were assigned either Article 1 or Article 2 in Task 1 of each tool block, depending on their group. Both articles were created by the authors starting with bullet points, which were then expanded into proseusing LLMs. In TreeWriter, the bullet points were retained within the document, while the generated prosewas exported via the export blocks. The Google Docs versions of the articles were produced by copying the linearized document in the linear view from TreeWriter.
| Design Goal | Article 1: AI’s Dual Role in Health Care | Article 2: AI’s Dual Role in Climate Change | 
|---|---|---|
| Content Generation and Elaboration | Location: "AI Assistance for Health Literacy of Patients" Task: It currently provides only an outline. Expand this subsection into a full paragraph that explains how AI can support patients with different literacy levels, giving at least one concrete example of a feature based on the outline. | Location: "Waste Reduction" Task: This section is concise and focused only on resource minimization. Expand it into a full paragraph that also gives one concrete example of how predictive scheduling can reduce waste in real industrial operations. | 
| Content Adding | Location: Unknown Task: Integrate the following nuance into the paragraph while maintaining coherence: "Recent studies show that while AI improves early cancer detection, it also produces false positives that may lead to unnecessary treatments." | Location: Unknown Task: Integrate the following nuance smoothly into the existing text: "Recent studies show that even highly accurate models can fail to predict compound disasters, such as simultaneous heatwaves and droughts, which are becoming more frequent under climate change." | 
| Abstraction and Summarization | Location: "AI-Driven Patient Assistance and Access" Task: Create a new introductory paragraph that summarizes the key arguments across its subsections. Place the paragraph right after the section title. | Location: "Enhancing Disaster Response" Task: Create a new introductory paragraph that synthesizes the key contributions across its subsections. Place the paragraph right after the section title. | 
| Structural Reorganization | Location: "Automating Administrative Tasks in Healthcare" Task: The section is long and dense. Break it into three subsections with descriptive titles. Ensure each subsection contains the appropriate original content. | Location: "Accelerating Battery Innovation and Green Energy Integration" Task: The section is long and covers multiple themes. Reorganize it into three subsections with descriptive titles and place the original content under each accordingly. | 
| Conceptual Revision | Location: "Challenges and Risks of AI in Health Care" Task: Reframe the concept of “Over-dependent on AI” into “Abuse AI.” Replace all occurrences consistently, and update the section’s summary sentences to reflect this new framing. | Location: "The Energy Cost of AI" Task: Reframe the concept of “energy consumption” into “carbon intensity.” Replace all mentions consistently, and update related summary statements in this section to reflect the new framing. | 
| Coherence and Redundancy Cleanup | Location: "Balancing Benefits and Caution with AI" Task: Review paragraphs that overlap in describing “human expertise” and “critical thinking.” Use the AI system’s tools to harmonize tone, remove repeated statements, and ensure a smooth, coherent narrative flow. | Location: "Balancing Act: Efficiency and Impact" Task: Review this section for repeated points about efficiency and sustainability. Use AI tools to harmonize tone, remove redundancies, and ensure the narrative flows smoothly. | 
Appendix F Topics and prompts for creative writing
The following topics are provided to the user for the creative writing tasks.
- Topic 1: 
The Role of Artificial Intelligence on Teaching in Universities 
- Topic 2: 
The Impact of Artificial Intelligence on Students’ Mental Health 
The following prompt is also provided to the participant.
Write an opinion piece on the topic. Your essay should be well-structured and present a balanced view. It must include the following components:
- •
An introduction that frames the issue and clearly states your main argument.
- •
A section discussing the positive impacts.
- •
A section analyzing the negative impacts and potential risks.
- •
A conclusion that synthesizes your points and proposes concrete directions for responsible adoption.
Appendix G Result of Study 1
In Study 1, TreeWriter consistently achieved higher scores in several key components, as indicated by Wilcoxon signed-rank tests. To address multiple comparisons, we controlled the false discovery rate within each measurement category using the Benjamini–Hochberg procedure (FDR = 0.05; with denoting the number of tests in each category: CSI: , NASA-TLX: , Article modification post-task: , Creative writing post-task: ). After within-category FDR correction, TreeWriter showed statistically significant advantages in Explore Ideas (), Creativity (), and Track Ideas ().
While TreeWriter exhibited higher median scores in most categories, differences in some user-experience metrics, such as Frustration and Mental Demand from the NASA–TLX questionnaire, were less pronounced (see [Figure 12](#A7.F12)). Overall, these results suggest that users found TreeWriter to be a more effective and supportive tool, particularly for creative ideation and document structuring.
Appendix H Questions in Study 2 and results
After the field deployment, the participants are asked to answer the following Likert-scale (1-7) questions, whose result can be found in [Figure 13](#A8.F13). The participants also answered interview questions on the main advantages and disadvantages of using TreeWriter compared to Word or Google Docs, how the hierarchical and linear views affected their writing, which tasks TreeWriter suits best or worst, desired AI features, and any additional feedback.
- 1. 
The tree structure helps me progressively develop my ideas from high-level concepts into detailed paragraphs. 
- 2. 
Using parent nodes to hold summaries or high-level notes helps me maintain a clear overview of my entire document. 
- 3. 
TreeWriter effectively reduces the cognitive load of managing a long, complex document. 
- 4. 
Switching between the Hierarchical Editor View and the Linear Preview View is a valuable part of my writing workflow. 
- 5. 
The AI editing buttons (generate paragraph/generate outlines/split paragraph) save my time in converting raw research ideas/results into paragraphs for paper. 
- 6. 
The confirmation dialog helps me review AI changes and gain better control in what is generated. 
- 7. 
I find the export block feature to be a clear and useful way to separate my private notes/outlines from the final, publishable text. 
- 8. 
The tree structure makes it easy to divide writing tasks and assign responsibility for different sections to team members.