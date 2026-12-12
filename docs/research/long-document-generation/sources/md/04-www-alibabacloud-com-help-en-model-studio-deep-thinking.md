Deep thinking models reason before responding, improving accuracy on complex tasks like logical reasoning and math.
This article describes how to call the Deep Think model via the OpenAI-compatible Chat Completion interface or the DashScope interface. For Responses API usage, see:
[Deep Think](/help/en/model-studio/compatibility-with-openai-responses-api#example-deep-thinking-title).
Demo
The following is a conversation example of the Deep Think model, showing how the model first performs reasoning and then gives an answer.
| User Question 9.9 and 9.11, which is larger? Thinking Process (reasoning_content field) First, the user's question is: "9.9 and 9.11, which is larger", which appears to be comparing two numbers: 9.9 and 9.11. I need to understand the meaning of these numbers. In mathematics, 9.9 is equivalent to 9.90, and 9.11 is 9.11. To compare them, I should treat them as decimals. 9.9 is 9 + 9/10 = 9.9, while 9.11 is 9 + 11/100 = 9.11. Now, compare 9.9 and 9.11: 9.9 is equal to 9.90 (because 9.9 = 9.90), and 9.11 is 9.11. Now, compare 9.90 with 9.11: 9.90 is greater than 9.11, because 90/100 > 11/100. More precisely: 9.9 = 99/10 = 990/100, 9.11 = 911/100, compare 990/100 with 911/100, obviously 990 > 911, so 990/100 > 911/100, therefore 9.9 > 9.11. I can also look directly at the decimal part: the decimal part of 9.9 is 0.9, and the decimal part of 9.11 is 0.11. 0.9 is greater than 0.11, because 0.9 = 0.90 > 0.11. So, 9.9 is greater than 9.11. Model response(content field) Conclusion: 9.9 is greater than 9.11. | 
You can also open a model in the [Experience Center](https://modelstudio.console.alibabacloud.com/ap-southeast-1/model/experience/text) of the Model Studio console, turn on Deep Thinking, and view the reasoning process directly.
Usage
The Bailian Deep Think Model is divided into two modes:
- 
Mixed Thinking Mode: Thinking can be enabled or disabled per request, and the control parameters vary by model. The following example uses enable_thinking, the values are as follows:- Set totrue: the model thinks before responding;
- Set tofalse: the model responds directly;
 OpenAI Compatible# Import dependencies and create the client... completion = client.chat.completions.create( model="qwen4-max", # Select the model messages=[{"role": "user", "content": "Who are you"}], # enable_thinking is not an OpenAI standard parameter; pass it through extra_body extra_body={"enable_thinking":True}, # Call with streaming output stream=True, # Include token usage in the final streamed chunk stream_options={ "include_usage": True } )DashScopeQwen3.5 series DashScope API uses a multimodal interface, the following example will throw an error url error. For the calling method, please refer to[Enable/Disable Thinking Mode](/help/en/model-studio/vision#bc67a9a2bd2of).# Import dependencies and create the client... response = client.multimodal.chat.create( # Replace with another deep thinking model as needed model="qwen4-max", messages=messages, enable_thinking=True, stream=True, # Streaming is incremental by default: each chunk contains only newly generated content. )
- Set to
- 
Thinking-only mode: The model always thinks before replying and cannot be disabled. Except that you do not need to set the enable_thinkingparameter, the request format is consistent with the hybrid thinking mode.
The thinking content is returned through thereasoning_contentfield, and the reply content is returned through thecontentfield. Deep Think requires additional reasoning time. The examples in this article use streaming calling by default (recommended, you can view the Thinking Process in real time and avoid long waits). The commercial Deep Think model also supports non-streaming (synchronous) Output. For usage and precautions, see theFAQbelow; some models (such as qwen3.5-122b-a10b, qwen3.5-27b and other open-source versions) only support Stream Output, and non-streaming calling will report an error.
Supported Models
Qwen4
Qwen4 (Hybrid thinking mode, thinking mode enabled by default): qwen4-max, qwen4-35b-a3b.
Qwen3.8
Qwen3.8 Max Series (Hybrid thinking mode, thinking mode enabled by default): qwen3.8-max
Qwen3.8 Flash series (Hybrid thinking mode, thinking mode enabled by default): qwen3.8-flash
Qwen3.8 open-source series (Hybrid thinking mode, thinking mode enabled by default): qwen3.8-27b
Qwen3.8 open-source series (Supports thinking mode only): qwen3.8-2.4t-a95b
Qwen3.8 Omni series (Hybrid thinking mode, thinking mode enabled by default): qwen3.8-omni-flash. Adjust thinking effort via reasoning_effort. For more information, see [Thinking mode configuration](/help/en/model-studio/qwen-omni#bc67a9a2bd2of).
Qwen3.7
Qwen3.7 Max series (Hybrid thinking mode, thinking mode enabled by default): qwen3.7-max, qwen3.7-max-2026-05-20, qwen3.7-max-2026-06-08
Qwen3.7 Max series (Only thinking mode supported): qwen3.7-max-preview, qwen3.7-max-2026-05-17
Qwen3.7 Plus series (Hybrid thinking mode, thinking mode enabled by default): qwen3.7-plus, qwen3.7-plus-2026-05-26
Qwen3.7 Flash series (Hybrid thinking mode, thinking mode enabled by default): qwen3.7-flash, qwen3.7-flash-2026-07-15
Qwen3.6
Qwen3.6 Plus Series (Hybrid Thinking Mode, Thinking mode enabled by default): qwen3.6-plus, qwen3.6-plus-2026-04-02
Qwen3.6 Flash Series (Hybrid Thinking Mode, Thinking mode enabled by default): qwen3.6-flash, qwen3.6-flash-2026-04-16
Qwen3.6 Open Source Edition: qwen3.6-35b-a3b
Qwen3.5
- 
Commercial Edition
- Qwen3.5 Plus Series (Hybrid Thinking Mode, Thinking mode enabled by default): qwen3.5-plus, qwen3.5-plus-2026-02-15
- Qwen3.5 Flash series (Hybrid thinking mode, Thinking mode enabled by default): qwen3.5-flash, qwen3.5-flash-2026-02-23
 
Qwen3
- 
Commercial version
- Qwen Plus Series (Hybrid thinking mode, thinking mode not enabled by default): qwen-plus, qwen-plus-latest, qwen-plus-2025-04-28 and later snapshot models
- Qwen Flash Series (Hybrid thinking mode, thinking mode not enabled by default): qwen-flash, qwen-flash-2025-07-28 and later snapshot models
 
DeepSeek
- deepseek-v4.1-flash-1017supports deep thinking.
- Hybrid thinking mode, thinking mode enabled by default: deepseek-v4.1-flash, deepseek-v4-pro
- Thinking-only mode: deepseek-r1 distillation models
GLM
- Thinking-only mode: glm-5.3
- Hybrid thinking mode, thinking mode enabled by default: glm-5.2, glm-5.2-fast-preview, glm-5.1, glm-5
Kimi
- Hybrid thinking mode, thinking mode enabled by default: kimi-k3.1-pro
- Hybrid thinking mode, thinking mode disabled by default: kimi-k2.6, kimi-k2.5
- Thinking-only mode: kimi-k2.7-code
MiniMax
Thinking-only mode: MiniMax-M2.5
Quick Start
API usage prerequisite: Already[Obtain and Configure API Key](/help/en/model-studio/get-api-key)and complete[Configure API Key to environment variables](/help/en/model-studio/get-api-key). If Pass SDK Calling, need[Install OpenAI Or DashScope SDK](/help/en/model-studio/install-sdk)(DashScope Java SDK requires at least 2.19.4 Version).
The following code uses stream Calling qwen4-max Enable thinking mode as an example.
OpenAI Compatible
Python
Sample Code
from openai import OpenAI
import os
# Initialize the OpenAI client
client = OpenAI(
    # API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
    # If the environment variable is unset, insert your Model Studio API key: api_key="sk-xxx"
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    # Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)
messages = [{"role": "user", "content": "Who are you"}]
completion = client.chat.completions.create(
    model="qwen4-max",  # Replace with other deep-thinking models as needed
    messages=messages,
    extra_body={"enable_thinking": True},
    stream=True,
    stream_options={
        "include_usage": True
    },
)
reasoning_content = ""  # Full thought process
answer_content = ""  # Full response
is_answering = False  # Whether in the response stage
print("\n" + "=" * 20 + "Thinking Process" + "=" * 20 + "\n")
for chunk in completion:
    if not chunk.choices:
        print("\nUsage:")
        print(chunk.usage)
        continue
    delta = chunk.choices[0].delta
    # Collect only thinking content
    if hasattr(delta, "reasoning_content") and delta.reasoning_content is not None:
        if not is_answering:
            print(delta.reasoning_content, end="", flush=True)
        reasoning_content += delta.reasoning_content
    # Received content, start responding
    if hasattr(delta, "content") and delta.content:
        if not is_answering:
            print("\n" + "=" * 20 + "Complete Response" + "=" * 20 + "\n")
            is_answering = True
        print(delta.content, end="", flush=True)
        answer_content += delta.content
Response
====================Thinking Process====================
Okay, the user asked "Who are you". I need to give an accurate and friendly answer. First, I must confirm my identity: I am Qwen, developed by the Tongyi Lab of Alibaba Group. Next, I should describe my main capabilities, such as answering questions, writing content, and logical reasoning. I should also keep a warm tone and avoid being too technical, so the user feels at ease. Avoid complex terminology and keep the answer concise and clear. In addition, I could add some interactive elements, inviting the user to ask questions and encouraging further conversation. Finally, check for any missing key information, such as my Chinese name "Qianwen" and English name "Qwen", as well as the company and lab I belong to. Make sure the answer is comprehensive and meets the user's expectations.
====================Complete Response====================
Hello! I am Qwen, a large language model independently developed by the Tongyi Lab of Alibaba Group. I can answer questions, write content, perform logical reasoning, and write code, aiming to provide users with high-quality information and services. You can just call me Qwen. Is there anything I can help you with?
Node.js
Sample Code
import OpenAI from "openai";
import process from 'process';
// Initialize the openai client
const openai = new OpenAI({
    apiKey: process.env.DASHSCOPE_API_KEY, // Read from environment variable
    // Singapore base_url. For a Virginia model, use https://{WorkspaceId}.us-east-1.maas.aliyuncs.com/compatible-mode/v1
    // Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    baseURL: 'https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1'
});
let reasoningContent = '';
let answerContent = '';
let isAnswering = false;
async function main() {
    try {
        const messages = [{ role: 'user', content: 'Who are you' }];
        const stream = await openai.chat.completions.create({
            model: 'qwen-plus',
            messages,
            stream: true,
            enable_thinking: true
        });
        console.log('\n' + '='.repeat(20) + 'Thinking Process' + '='.repeat(20) + '\n');
        for await (const chunk of stream) {
            if (!chunk.choices?.length) {
                console.log('\nUsage:');
                console.log(chunk.usage);
                continue;
            }
            const delta = chunk.choices[0].delta;
            // Collect only thinking content
            if (delta.reasoning_content !== undefined && delta.reasoning_content !== null) {
                if (!isAnswering) {
                    process.stdout.write(delta.reasoning_content);
                }
                reasoningContent += delta.reasoning_content;
            }
            // Received content, start responding
            if (delta.content !== undefined && delta.content) {
                if (!isAnswering) {
                    console.log('\n' + '='.repeat(20) + 'Complete Response' + '='.repeat(20) + '\n');
                    isAnswering = true;
                }
                process.stdout.write(delta.content);
                answerContent += delta.content;
            }
        }
    } catch (error) {
        console.error('Error:', error);
    }
}
main();
Response
====================Thinking Process====================
Okay, the user asked "Who are you". I need to state my identity. First, I should clearly say that I am Qwen, a large language model developed by Alibaba Cloud. Next, I can mention my main capabilities, such as answering questions, writing content, and logical reasoning. I should also highlight my multilingual support, including Chinese and English, so the user knows I can handle requests in different languages. In addition, I could briefly explain my use cases, such as help with study, work, and daily life. However, the question is quite direct and probably does not need too much detail, so I will keep the answer concise. At the same time, I should keep a friendly tone and invite the user to ask further questions. I will also check whether any key information is missing, such as my version or the latest updates, though the user likely does not need that much detail. Finally, make sure the answer is accurate and contains no incorrect information.
====================Complete Response====================
I am Qwen, a large language model independently developed by the Tongyi Lab of Alibaba Group. I can handle a variety of tasks such as answering questions, writing content, logical reasoning, and programming, and I support multiple languages including Chinese and English. If you have any questions or need help, feel free to let me know anytime!
HTTP
Sample Code
curl
# ======= Important notes =======
# Singapore base_url: https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions
# For a Virginia model, set base_url to https://{WorkspaceId}.us-east-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions
# === Delete this comment before running ===
curl -X POST https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions \
-H "Authorization: Bearer $DASHSCOPE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
    "model": "qwen4-max",
    "messages": [
        {
            "role": "user",
            "content": "Who are you"
        }
    ],
    "stream": true,
    "stream_options": {
        "include_usage": true
    },
    "enable_thinking": true
}'
Response
The following response example uses qwen3.8-max to illustrate the response fields.
data: {"choices":[{"delta":{"content":null,"role":"assistant","reasoning_content":""},"index":0,"logprobs":null,"finish_reason":null}],"object":"chat.completion.chunk","usage":null,"created":1745485391,"system_fingerprint":null,"model":"qwen3.8-max","id":"chatcmpl-e2edaf2c-8aaf-9e54-90e2-b21dd5045503"}
.....
data: {"choices":[{"finish_reason":"stop","delta":{"content":"","reasoning_content":null},"index":0,"logprobs":null}],"object":"chat.completion.chunk","usage":null,"created":1745485391,"system_fingerprint":null,"model":"qwen3.8-max","id":"chatcmpl-e2edaf2c-8aaf-9e54-90e2-b21dd5045503"}
data: {"choices":[],"object":"chat.completion.chunk","usage":{"prompt_tokens":10,"completion_tokens":360,"total_tokens":370},"created":1745485391,"system_fingerprint":null,"model":"qwen3.8-max","id":"chatcmpl-e2edaf2c-8aaf-9e54-90e2-b21dd5045503"}
data: [DONE]
DashScope
Qwen3.5 series DashScope API uses a multimodal interface, the following example will report an error
url error. For the calling method please see[Enable/Disable Deep Think mode](/help/en/model-studio/vision#bc67a9a2bd2of).
Python
Sample Code
import os
import dashscope
# This configuration is for the Singapore region. Replace {WorkspaceId} with your actual workspace ID. The region value varies by region.
client = dashscope.Client(
    # If the environment variable is not configured, replace the following line with your Model Studio API key: api_key = "sk-xxx",
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)
messages = [{"role": "user", "content": [{"text": "Who are you?"}]}]
completion = client.multimodal.chat.create(
    # Replace with another deep thinking model as needed
    model="qwen4-max",
    messages=messages,
    enable_thinking=True,
    stream=True,
    # Streaming is incremental by default: each chunk contains only newly generated content.
)
# Define the complete thinking process
reasoning_content = ""
# Define the complete response
answer_content = ""
# Determine if the thinking process has ended and the response has begun
is_answering = False
print("=" * 20 + "Thinking Process" + "=" * 20)
for chunk in completion:
    # Get the current chunk content (incremental output by default)
    content_text = chunk.choices[0].delta.content or ""
    reasoning_text = chunk.choices[0].delta.reasoning_content or ""
    # Ignore the chunk if both reasoning and response content are empty
    if content_text == "" and reasoning_text == "":
        pass
    else:
        # If this is reasoning content
        if reasoning_text != "" and content_text == "":
            print(reasoning_text, end="", flush=True)
            reasoning_content += reasoning_text
        # If this is response content
        elif content_text != "":
            if not is_answering:
                print("\n" + "=" * 20 + "Complete Response" + "=" * 20)
                is_answering = True
            print(content_text, end="", flush=True)
            answer_content += content_text
# Uncomment the following code to print the full reasoning process and response
# print("=" * 20 + "Full thought process" + "=" * 20 + "\n")
# print(f"{reasoning_content}")
# print("=" * 20 + "Full response" + "=" * 20 + "\n")
# print(f"{answer_content}")
Response
====================Thinking Process====================
Okay, the user asked: "Who are you?" I need to answer this question. First, I must clarify my identity: I am Qwen, a large language model developed by Alibaba Cloud. Next, I should explain my functions and uses, such as answering questions, writing content, and logical reasoning. At the same time, I should emphasize that my goal is to be the user's capable assistant, providing help and support.
When phrasing the answer, keep it conversational and avoid technical jargon or complex sentences. I can add some friendly expressions, such as "Hi there~", to make the conversation more natural. Also, make sure the information is accurate and no key points are missed, such as my developer, main capabilities, and use cases.
I should also consider possible follow-up questions from the user, such as specific application examples or technical details, so the answer can include some hooks that guide the user to ask more. For example, mentioning "whether it is everyday questions or domain-specific problems, I will do my best to help" is both comprehensive and open-ended.
Finally, check whether the answer flows well and contains no repetitive or redundant information, keeping it concise and clear. At the same time, balance friendliness and professionalism so the user finds me both approachable and reliable.
====================Complete Response====================
Hi there~ I am Qwen, a large language model developed by Alibaba Cloud. I can answer questions, write content, perform logical reasoning, program, and more, aiming to provide users with help and support. Whether it is everyday questions or domain-specific problems, I will do my best to help. What can I do for you?
Java
Sample Code
// dashscope SDK version >= 2.19.4
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import com.alibaba.dashscope.aigc.multimodalconversation.MultiModalConversation;
import com.alibaba.dashscope.aigc.multimodalconversation.MultiModalConversationParam;
import com.alibaba.dashscope.aigc.multimodalconversation.MultiModalConversationResult;
import com.alibaba.dashscope.common.MultiModalMessage;
import com.alibaba.dashscope.common.Role;
import com.alibaba.dashscope.exception.ApiException;
import com.alibaba.dashscope.exception.InputRequiredException;
import com.alibaba.dashscope.exception.NoApiKeyException;
import com.alibaba.dashscope.exception.UploadFileException;
import io.reactivex.Flowable;
import java.lang.System;
import com.alibaba.dashscope.utils.Constants;
public class Main {
    static {
        // Singapore base_url. For a Virginia model, use https://{WorkspaceId}.us-east-1.maas.aliyuncs.com/api/v1
        // Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
        Constants.baseHttpApiUrl="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1";
    }
    private static final Logger logger = LoggerFactory.getLogger(Main.class);
    private static StringBuilder reasoningContent = new StringBuilder();
    private static StringBuilder finalContent = new StringBuilder();
    private static boolean isFirstPrint = true;
    private static void handleMultiModalConversationResult(MultiModalConversationResult message) {
        String reasoning = message.getOutput().getChoices().get(0).getMessage().getReasoningContent();
        List<Map<String, Object>> contentList = (List<Map<String, Object>>) message.getOutput().getChoices().get(0).getMessage().getContent();
        String content = (contentList != null && !contentList.isEmpty()) ? (String) contentList.get(0).get("text") : "";
        if (!reasoning.isEmpty()) {
            reasoningContent.append(reasoning);
            if (isFirstPrint) {
                System.out.println("====================Thinking Process====================");
                isFirstPrint = false;
            }
            System.out.print(reasoning);
        }
        if (!content.isEmpty()) {
            finalContent.append(content);
            if (!isFirstPrint) {
                System.out.println("\n====================Complete Response====================");
                isFirstPrint = true;
            }
            System.out.print(content);
        }
    }
    private static MultiModalConversationParam buildMultiModalConversationParam(MultiModalMessage userMsg) {
        return MultiModalConversationParam.builder()
                 // API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
                // If you haven't configured an environment variable, replace the next line with your Alibaba Cloud Model Studio API key: .apiKey("sk-xxx")
                .apiKey(System.getenv("DASHSCOPE_API_KEY"))
                .model("qwen4-max")
                .enableThinking(true)
                .incrementalOutput(true)
                .messages(Arrays.asList(userMsg))
                .build();
    }
    public static void streamCallWithMessage(MultiModalConversation conv, MultiModalMessage userMsg)
            throws NoApiKeyException, ApiException, InputRequiredException, UploadFileException {
        MultiModalConversationParam param = buildMultiModalConversationParam(userMsg);
        Flowable<MultiModalConversationResult> result = conv.streamCall(param);
        result.blockingForEach(message -> handleMultiModalConversationResult(message));
    }
    public static void main(String[] args) {
        try {
            MultiModalConversation conv = new MultiModalConversation();
            MultiModalMessage userMsg = MultiModalMessage.builder().role(Role.USER.getValue()).content(Arrays.asList(Collections.singletonMap("text", "Who are you?"))).build();
            streamCallWithMessage(conv, userMsg);
//             Print final result
//            if (reasoningContent.length() > 0) {
//                System.out.println("\n====================Full response====================");
//                System.out.println(finalContent.toString());
//            }
        } catch (ApiException | NoApiKeyException | InputRequiredException | UploadFileException e) {
            logger.error("An exception occurred: {}", e.getMessage());
        }
        System.exit(0);
    }
}
Response
====================Thinking Process====================
Okay, the user asked "Who are you?". I need to answer according to the previous settings. First, my role is Qwen, a large language model from Alibaba Group. I should keep it conversational, concise, and easy to understand.
The user may be new to me, or wants to confirm my identity. I should first answer directly who I am, then briefly describe my functions and uses, such as answering questions, writing content, and programming. I should also mention multilingual support so the user knows I can handle needs in different languages.
In addition, per the guidelines, I should stay personable, so the tone should be friendly, possibly with emojis to add warmth. Meanwhile, I may need to guide the user to ask further questions or use my features, for example asking what they need help with.
Note not to use complex terminology and avoid being long-winded. Check for any missed key points, such as multilingual support and specific capabilities. Make sure the answer meets all the requirements, including a conversational tone and conciseness.
====================Complete Response====================
Hello! I am Qwen, a large language model from Alibaba Group. I can answer questions and write content — such as stories, official documents, emails, and scripts — as well as perform logical reasoning, write code, express opinions, and play games. I am proficient in multiple languages, including but not limited to Chinese, English, German, French, and Spanish. What can I help you with?
HTTP
Sample Code
curl
# ======= Important notes =======
# API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
# Singapore URL: https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation
# For a Virginia model, set base_url to https://{WorkspaceId}.us-east-1.maas.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation
# === Delete this comment before running ===
curl -X POST "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation" \
-H "Authorization: Bearer $DASHSCOPE_API_KEY" \
-H "Content-Type: application/json" \
-H "X-DashScope-SSE: enable" \
-d '{
    "model": "qwen4-max",
    "input":{
        "messages":[
            {
                "role": "user",
                "content": [{"text": "Who are you?"}]
            }
        ]
    },
    "parameters":{
        "enable_thinking": true,
        "incremental_output": true,
        "result_format": "message"
    }
}'
Response
id:1
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"Well","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":14,"input_tokens":11,"output_tokens":3},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:2
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":",","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":15,"input_tokens":11,"output_tokens":4},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:3
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":" the user","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":16,"input_tokens":11,"output_tokens":5},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:4
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":" asked","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":17,"input_tokens":11,"output_tokens":6},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:5
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"\"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":18,"input_tokens":11,"output_tokens":7},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
......
id:358
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" help","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":373,"input_tokens":11,"output_tokens":362},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:359
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":",","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":374,"input_tokens":11,"output_tokens":363},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:360
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" feel","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":375,"input_tokens":11,"output_tokens":364},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:361
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" free","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":376,"input_tokens":11,"output_tokens":365},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:362
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" to tell me","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":377,"input_tokens":11,"output_tokens":366},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:363
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"!","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":378,"input_tokens":11,"output_tokens":367},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:364
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"","role":"assistant"},"finish_reason":"stop"}]},"usage":{"total_tokens":378,"input_tokens":11,"output_tokens":367},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
Core Capabilities
Switch Thinking/Non-Thinking Mode
Enabling thinking mode can improve response quality, but will increase response latency and Token consumption. When using models with hybrid thinking mode, you can dynamically switch based on problem complexity without changing the model:
- Simple tasks (daily chat, simple Q&A): Setenable_thinkingtofalseto disable thinking;
- Complex tasks (logical reasoning, Code generation, mathematical solutions): Setenable_thinkingtotrueEnable thinking.
OpenAI Compatible
Importantenable_thinkingNon-OpenAI standard parameter. If using the OpenAI Python SDK, pass it via extra_body. In the Node.js SDK, pass it as a top-level parameter.
Python
Sample Code
from openai import OpenAI
import os
# Initialize the OpenAI client
client = OpenAI(
    # If the environment variable is unset, insert your Model Studio API key: api_key="sk-xxx"
    # API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    # Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)
messages = [{"role": "user", "content": "Who are you"}]
completion = client.chat.completions.create(
    model="qwen4-max",
    messages=messages,
    # Set enable_thinking through extra_body to enable thinking
    extra_body={"enable_thinking": True},
    stream=True,
    stream_options={
        "include_usage": True
    },
)
reasoning_content = ""  # Full thought process
answer_content = ""  # Full response
is_answering = False  # Whether in the response stage
print("\n" + "=" * 20 + "Thinking Process" + "=" * 20 + "\n")
for chunk in completion:
    if not chunk.choices:
        print("\n" + "=" * 20 + "Token Usage" + "=" * 20 + "\n")
        print(chunk.usage)
        continue
    delta = chunk.choices[0].delta
    # Collect only thinking content
    if hasattr(delta, "reasoning_content") and delta.reasoning_content is not None:
        if not is_answering:
            print(delta.reasoning_content, end="", flush=True)
        reasoning_content += delta.reasoning_content
    # Received content, start responding
    if hasattr(delta, "content") and delta.content:
        if not is_answering:
            print("\n" + "=" * 20 + "Complete Response" + "=" * 20 + "\n")
            is_answering = True
        print(delta.content, end="", flush=True)
        answer_content += delta.content
Response
====================Thinking Process====================
Well, the user asked "Who are you". I need to first figure out what they want to know. They may be encountering me for the first time, or want to confirm my identity. I should first introduce myself as Qwen, developed by the Tongyi Lab. Then I should describe my capabilities, such as answering questions, writing content, and programming, so the user understands what help I can provide. I should also mention that I support multiple languages, so international users know they can communicate in different languages. Finally, stay friendly and invite them to ask questions, which encourages further interaction. Keep it concise and clear, avoid too much technical jargon, and make it easy for the user to understand. The user probably wants a quick overview of my capabilities, so focus on functions and uses. Also check for missing information, such as whether to mention Alibaba Group or more technical details. But the user may only need basic information, not too much depth. Make sure the answer is friendly and professional, and encourage the user to keep asking questions.
====================Complete Response====================
I am Qwen, a large language model developed by the Tongyi Lab. I can help you answer questions, write content, program, express opinions, and more, and I support multilingual communication. What can I help you with?
====================Token Usage====================
CompletionUsage(completion_tokens=221, prompt_tokens=10, total_tokens=231, completion_tokens_details=CompletionTokensDetails(accepted_prediction_tokens=None, audio_tokens=None, reasoning_tokens=172, rejected_prediction_tokens=None), prompt_tokens_details=PromptTokensDetails(audio_tokens=None, cached_tokens=0))
Node.js
Sample Code
import OpenAI from "openai";
import process from 'process';
// Initialize the OpenAI client
const openai = new OpenAI({
    // If the environment variable is unset, insert your Model Studio API key: apiKey: "sk-xxx"
    apiKey: process.env.DASHSCOPE_API_KEY,
    // Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    baseURL: 'https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1'
});
let reasoningContent = ''; // Full thought process
let answerContent = ''; // Full response
let isAnswering = false; // Whether in the response stage
async function main() {
    try {
        const messages = [{ role: 'user', content: 'Who are you' }];
        const stream = await openai.chat.completions.create({
            model: 'qwen-plus',
            messages,
            // In the Node.js SDK, pass nonstandard parameters such as enable_thinking as top-level properties, without extra_body
            enable_thinking: true,
            stream: true,
            stream_options: {
                include_usage: true
            },
        });
        console.log('\n' + '='.repeat(20) + 'Thinking Process' + '='.repeat(20) + '\n');
        for await (const chunk of stream) {
            if (!chunk.choices?.length) {
                console.log('\n' + '='.repeat(20) + 'Token Usage' + '='.repeat(20) + '\n');
                console.log(chunk.usage);
                continue;
            }
            const delta = chunk.choices[0].delta;
            // Collect only thinking content
            if (delta.reasoning_content !== undefined && delta.reasoning_content !== null) {
                if (!isAnswering) {
                    process.stdout.write(delta.reasoning_content);
                }
                reasoningContent += delta.reasoning_content;
            }
            // Received content, start responding
            if (delta.content !== undefined && delta.content) {
                if (!isAnswering) {
                    console.log('\n' + '='.repeat(20) + 'Complete Response' + '='.repeat(20) + '\n');
                    isAnswering = true;
                }
                process.stdout.write(delta.content);
                answerContent += delta.content;
            }
        }
    } catch (error) {
        console.error('Error:', error);
    }
}
main();
Response
====================Thinking Process====================
Well, the user asked "Who are you". I need to first figure out what they want to know. They may be encountering me for the first time, or want to confirm my identity. I should first introduce my name and identity: Qwen, a large language model independently developed by the Tongyi Lab of Alibaba Group. Next, I should mention my capabilities, such as answering questions, writing content, programming, and expressing opinions, so the user understands what I can do. I should also mention that I support multiple languages, which international users will find useful. Finally, invite them to ask questions, staying friendly and open. Use simple, easy-to-understand language and avoid too much technical jargon. The user may need help, or may just be curious, so the response should be warm and encourage further interaction. Also, consider whether the user has deeper needs, such as testing my abilities or looking for specific help, but a first answer should focus on basic information and guidance. Keep it conversational without complex sentences so the message gets across effectively.
====================Complete Response====================
Hello! I am Qwen, a large language model independently developed by the Tongyi Lab of Alibaba Group. I can help you answer questions, write content (such as stories, official documents, emails, and scripts), perform logical reasoning, write code, and even express opinions and play games. I support multiple languages, including but not limited to Chinese, English, German, French, and Spanish.
If you have any questions or need help, feel free to let me know anytime!
====================Token Usage====================
{
  prompt_tokens: 10,
  completion_tokens: 288,
  total_tokens: 298,
  completion_tokens_details: { reasoning_tokens: 188 },
  prompt_tokens_details: { cached_tokens: 0 }
}
HTTP
Sample Code
curl
# ======= Important notes =======
# API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
# Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
# === Delete this comment before running ===
curl -X POST https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions \
-H "Authorization: Bearer $DASHSCOPE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
    "model": "qwen4-max",
    "messages": [
        {
            "role": "user",
            "content": "Who are you"
        }
    ],
    "stream": true,
    "stream_options": {
        "include_usage": true
    },
    "enable_thinking": true
}'
DashScope
The DashScope API of the Qwen3.5 series uses a multimodal interface. The following example will throw an error
url error. For the calling method, see[Enable/Disable Thinking Mode](/help/en/model-studio/vision#bc67a9a2bd2of).
Python
Sample Code
import os
import dashscope
# This configuration is for the Singapore region. Replace {WorkspaceId} with your actual workspace ID. The region value varies by region.
client = dashscope.Client(
    # If the environment variable is unset, insert your Model Studio API key: api_key="sk-xxx"
    # API keys differ by region. Get an API key: see https://www.alibabacloud.com/help/model-studio/regions
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)
# Initialize request parameters
messages = [{"role": "user", "content": [{"text": "Who are you?"}]}]
completion = client.multimodal.chat.create(
    model="qwen4-max",
    messages=messages,
    enable_thinking=True,  # Enable thinking
    stream=True,           # Enable streaming (incremental output by default)
)
reasoning_content = ""  # Full thought process
answer_content = ""     # Full response
is_answering = False    # Whether in the response stage
print("\n" + "=" * 20 + "Thinking Process" + "=" * 20 + "\n")
for chunk in completion:
    delta = chunk.choices[0].delta
    # Collect only thinking content
    if delta.reasoning_content:
        if not is_answering:
            print(delta.reasoning_content, end="", flush=True)
        reasoning_content += delta.reasoning_content
    # Start replying when content arrives
    if delta.content:
        if not is_answering:
            print("\n" + "=" * 20 + "Complete Response" + "=" * 20 + "\n")
            is_answering = True
        print(delta.content, end="", flush=True)
        answer_content += delta.content
print("\n" + "=" * 20 + "Token Usage" + "=" * 20 + "\n")
print(chunk.usage)
# After the loop, reasoning_content and answer_content contain the complete content
# Add further processing here as needed
# print(f"\n\nFull reasoning process:\n{reasoning_content}")
# print(f"\nFull response:\n{answer_content}")
Response
====================Thinking Process====================
Well, the user asked "Who are you?". I need to first figure out what they want to know. They may be encountering me for the first time, or want to confirm my identity. First, I should introduce my name, Qwen, and then explain that I am a large language model developed by the Tongyi Lab. Next, I may need to explain my capabilities, such as answering questions, writing content, and programming, so the user understands what I can do. I should also mention that I support multiple languages, so international users know they can communicate in different languages. Finally, stay friendly and invite them to ask questions to encourage further interaction. Use concise, easy-to-understand language and avoid too much technical jargon. The user may have deeper needs, such as testing my abilities or seeking help, so providing concrete examples would be better, like writing stories, official documents, or emails. Also make sure the answer is well structured, describing capabilities point by point, though bullet points may not be necessary — natural transitions work fine. In addition, emphasize that I am an AI assistant with no personal consciousness and that all my answers are based on training data, to avoid misunderstanding. I may need to check whether any important information is missing, such as multimodal capabilities or the latest updates, but based on previous replies, going too deep is probably unnecessary. In short, the answer should be comprehensive yet concise, friendly and helpful, making the user feel understood and supported.
====================Complete Response====================
I am Qwen, a large language model independently developed by the Tongyi Lab of Alibaba Group. I can help you:
1. **Answer questions**: Whether academic, common-sense, or domain-specific questions, I can try to answer them for you.
2. **Write content**: I can help you write stories, official documents, emails, scripts, and more.
3. **Logical reasoning**: I can help you with logical reasoning and problem solving.
4. **Programming**: I can understand and generate code in multiple programming languages.
5. **Multilingual support**: I support multiple languages, including but not limited to Chinese, English, German, French, and Spanish.
If you have any questions or need help, feel free to let me know anytime!
====================Token Usage====================
{"input_tokens": 11, "output_tokens": 405, "total_tokens": 416, "output_tokens_details": {"reasoning_tokens": 256}, "prompt_tokens_details": {"cached_tokens": 0}}
Java
Sample Code
// dashscope SDK version >= 2.19.4
import com.alibaba.dashscope.aigc.multimodalconversation.MultiModalConversation;
import com.alibaba.dashscope.aigc.multimodalconversation.MultiModalConversationParam;
import com.alibaba.dashscope.aigc.multimodalconversation.MultiModalConversationResult;
import com.alibaba.dashscope.common.MultiModalMessage;
import java.util.Collections;
import com.alibaba.dashscope.common.Role;
import com.alibaba.dashscope.exception.ApiException;
import com.alibaba.dashscope.exception.InputRequiredException;
import com.alibaba.dashscope.exception.NoApiKeyException;
import com.alibaba.dashscope.exception.UploadFileException;
import com.alibaba.dashscope.utils.Constants;
import io.reactivex.Flowable;
import java.lang.System;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
public class Main {
    private static final Logger logger = LoggerFactory.getLogger(Main.class);
    private static StringBuilder reasoningContent = new StringBuilder();
    private static StringBuilder finalContent = new StringBuilder();
    private static boolean isFirstPrint = true;
    private static void handleMultiModalConversationResult(MultiModalConversationResult message) {
        String reasoning = message.getOutput().getChoices().get(0).getMessage().getReasoningContent();
        List<Map<String, Object>> contentList = (List<Map<String, Object>>) message.getOutput().getChoices().get(0).getMessage().getContent();
        String content = (contentList != null && !contentList.isEmpty()) ? (String) contentList.get(0).get("text") : "";
        if (!reasoning.isEmpty()) {
            reasoningContent.append(reasoning);
            if (isFirstPrint) {
                System.out.println("====================Thinking Process====================");
                isFirstPrint = false;
            }
            System.out.print(reasoning);
        }
        if (!content.isEmpty()) {
            finalContent.append(content);
            if (!isFirstPrint) {
                System.out.println("\n====================Complete Response====================");
                isFirstPrint = true;
            }
            System.out.print(content);
        }
    }
    private static MultiModalConversationParam buildMultiModalConversationParam(MultiModalMessage userMsg) {
        return MultiModalConversationParam.builder()
                // If you haven't configured an environment variable, replace the next line with your Alibaba Cloud Model Studio API key: .apiKey("sk-xxx")
                .apiKey(System.getenv("DASHSCOPE_API_KEY"))
                .model("qwen4-max")
                .enableThinking(true)
                .incrementalOutput(true)
                .messages(Arrays.asList(userMsg))
                .build();
    }
    public static void streamCallWithMessage(MultiModalConversation conv, MultiModalMessage userMsg)
            throws NoApiKeyException, ApiException, InputRequiredException, UploadFileException {
        MultiModalConversationParam param = buildMultiModalConversationParam(userMsg);
        Flowable<MultiModalConversationResult> result = conv.streamCall(param);
        result.blockingForEach(message -> handleMultiModalConversationResult(message));
    }
    public static void main(String[] args) {
        try {
            // Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
            MultiModalConversation conv = new MultiModalConversation("http", "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1");
            MultiModalMessage userMsg = MultiModalMessage.builder().role(Role.USER.getValue()).content(Arrays.asList(Collections.singletonMap("text", "Who are you?"))).build();
            streamCallWithMessage(conv, userMsg);
//             Print final result
//            if (reasoningContent.length() > 0) {
//                System.out.println("\n====================Full response====================");
//                System.out.println(finalContent.toString());
//            }
        } catch (ApiException | NoApiKeyException | InputRequiredException | UploadFileException e) {
            logger.error("An exception occurred: {}", e.getMessage());
        }
        System.exit(0);
    }
}
Response
====================Thinking Process====================
Well, the user asked "Who are you?". I need to first figure out what they want to know. They may want to know my identity, or be testing my reactions. First, I should clearly answer that I am Qwen, a large language model from Alibaba Group. Then I may briefly introduce my capabilities, such as answering questions, writing content, and programming, so the user understands what I can do. I should also mention that I support multiple languages, so international users know they can communicate in different languages. Finally, stay friendly and invite them to ask questions, so they feel comfortable continuing the interaction. Keep the answer from getting too long while still covering the key information. The user may have follow-up questions about technical details or use cases, but the first answer should be concise and clear. Make sure no specialized terminology is used so all users can understand. Check whether any important information is missing, such as multilingual support and specific capability examples. Okay, this should cover the user's needs.
====================Complete Response====================
I am Qwen, a large language model from Alibaba Group. I can answer questions, write content (such as stories, official documents, emails, and scripts), perform logical reasoning, program, express opinions, play games, and more, supporting multilingual communication including but not limited to Chinese, English, German, French, and Spanish. If you have any questions or need help, you are welcome to let me know anytime!
HTTP
Sample Code
curl
# ======= Important notes =======
# API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
# Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
# === Delete this comment before running ===
curl -X POST "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation" \
-H "Authorization: Bearer $DASHSCOPE_API_KEY" \
-H "Content-Type: application/json" \
-H "X-DashScope-SSE: enable" \
-d '{
    "model": "qwen4-max",
    "input":{
        "messages":[
            {
                "role": "user",
                "content": [{"text": "Who are you?"}]
            }
        ]
    },
    "parameters":{
        "enable_thinking": true,
        "incremental_output": true,
        "result_format": "message"
    }
}'
Response
id:1
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"Well","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":14,"input_tokens":11,"output_tokens":3},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:2
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":",","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":15,"input_tokens":11,"output_tokens":4},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:3
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":" the user","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":16,"input_tokens":11,"output_tokens":5},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:4
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":" asked","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":17,"input_tokens":11,"output_tokens":6},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:5
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"\"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":18,"input_tokens":11,"output_tokens":7},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
......
id:358
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" help","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":373,"input_tokens":11,"output_tokens":362},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:359
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":",","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":374,"input_tokens":11,"output_tokens":363},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:360
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" feel","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":375,"input_tokens":11,"output_tokens":364},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:361
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" free","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":376,"input_tokens":11,"output_tokens":365},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:362
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":" to tell me","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":377,"input_tokens":11,"output_tokens":366},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:363
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"!","reasoning_content":"","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":378,"input_tokens":11,"output_tokens":367},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
id:364
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"","role":"assistant"},"finish_reason":"stop"}]},"usage":{"total_tokens":378,"input_tokens":11,"output_tokens":367},"request_id":"25d58c29-c47b-9e8d-a0f1-d6c309ec58b1"}
In addition, Qwen3 open-source hybrid thinking model and qwen-plus-2025-04-28 modelsupport dynamically controlling thinking mode through prompts.enable_thinkingWhentrue, add it to the prompt/no_thinkto disable thinking; in Multi-turn, to re-enable, add it to the latest prompt/think. The Model always follows the latest/think or /no_think instruction.
Limit Thinking Length
Deep thinking models can produce long reasoning processes, which increase latency and consume more tokens. Use the thinking_budget parameter to set the maximum number of tokens for the reasoning process. Once the limit is reached, the model immediately starts generating the response. kimi-k3.1-pro and kimi-k3 do not support this parameter, so it cannot limit their thinking length.
For supported models and their default values, see [Chat Completions parameters](/help/en/model-studio/qwen-api-via-openai-chat-completions#afcd41d2b57zf) and [DashScope parameters](/help/en/model-studio/qwen-api-via-dashscope#2a1c410015otp).
The examples below show only the key parameters. For the complete streaming example, see [Quick Start](#0be77a07d89w8).
OpenAI compatible
completion = client.chat.completions.create(
    model="qwen4-max",
    messages=messages,
    # Set the maximum number of tokens for the reasoning process
    extra_body={"enable_thinking": True, "thinking_budget": 50},
    stream=True,
)
DashScope
completion = client.multimodal.chat.create(
    model="qwen4-max",
    messages=messages,
    enable_thinking=True,
    # Set the maximum number of tokens for the reasoning process
    thinking_budget=50,
    stream=True,
)
Pass Thinking Process
kimi-k3.1-pro and kimi-k3 (deployed on Alibaba Cloud Model Studio) retain historical reasoning_content supplied by the client by default. We recommend returning historical assistant messages and their complete reasoning_content in multi-turn requests.
In Multi-turn, preserve_thinking controls whether the Model reads historical assistant message reasoning_content. When set to true, these thinking contents will be appended to the next-round input. The client needs to provide historical assistant messages and their messages in the request's reasoning_content. The Default Value of each model is based on [Chat Completions Parameter Description](/help/en/model-studio/qwen-api-via-openai-chat-completions).
ImportantFor supported models and their default values, see [Chat Completions parameters](/help/en/model-studio/qwen-api-via-openai-chat-completions#afcd41d2b57zf) and [DashScope parameters](/help/en/model-studio/qwen-api-via-dashscope#2a1c410015otp).
For the Qwen3.8 Max, Qwen3.7, Qwen3.6 and Kimi models that support this Parameter, if the historical messages do not contain
reasoning_content, enabling this Parameter will not cause an error.
After Enable, in the historical conversation
reasoning_contentwill be counted toward input Token count and billing.
OpenAI Compatible
Notepreserve_thinkingNon OpenAI standard Parameter, Use Python SDK needs to Pass extra_bodyin.
Python
Sample Code
from openai import OpenAI
import os
client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    # Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)
# First conversation turn
messages = [
    {"role": "user", "content": "I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one."}
]
first_reasoning = ""
first_content = ""
is_answering = False
completion = client.chat.completions.create(
    model="qwen4-max",
    messages=messages,
    extra_body={"enable_thinking": True},
    stream=True,
    stream_options={"include_usage": True},
)
print("=" * 20 + "Round 1 Thinking Process" + "=" * 20)
for chunk in completion:
    if not chunk.choices:
        continue
    delta = chunk.choices[0].delta
    if hasattr(delta, "reasoning_content") and delta.reasoning_content is not None:
        first_reasoning += delta.reasoning_content
        if not is_answering:
            print(delta.reasoning_content, end="", flush=True)
    if hasattr(delta, "content") and delta.content:
        if not is_answering:
            print("\n" + "=" * 20 + "Round 1 Response" + "=" * 20)
            is_answering = True
        print(delta.content, end="", flush=True)
        first_content += delta.content
# Second turn: pass the reasoning process and ask why Kafka was excluded
messages = [
    {"role": "user", "content": "I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one."},
    {
        "role": "assistant",
        "content": first_content,
        "reasoning_content": first_reasoning,
    },
    {"role": "user", "content": "Why did you exclude Kafka in your comparison?"},
]
reasoning_content = ""
answer_content = ""
is_answering = False
# Pass preserve_thinking through extra_body
completion = client.chat.completions.create(
    model="qwen4-max",
    messages=messages,
    extra_body={
        "enable_thinking": True,
        "preserve_thinking": True,
    },
    stream=True,
    stream_options={"include_usage": True},
)
print("\n" + "=" * 20 + "Round 2 Thinking Process" + "=" * 20)
for chunk in completion:
    if not chunk.choices:
        continue
    delta = chunk.choices[0].delta
    if hasattr(delta, "reasoning_content") and delta.reasoning_content is not None:
        if not is_answering:
            print(delta.reasoning_content, end="", flush=True)
        reasoning_content += delta.reasoning_content
    if hasattr(delta, "content") and delta.content:
        if not is_answering:
            print("\n" + "=" * 20 + "Round 2 Response" + "=" * 20)
            is_answering = True
        print(delta.content, end="", flush=True)
        answer_content += delta.content
Response
====================Round 1 Thinking Process====================
The user needs to choose a message queue for an e-commerce system with 10 million messages per day. Let me compare mainstream solutions across dimensions such as throughput, reliability, delayed messages, and transaction support...
RocketMQ: proven in Alibaba's e-commerce scenarios, natively supports transactional messages and delayed messages, strictly ordered at the partition level...
Kafka: extremely high throughput, but no native support for transactional or delayed messages; a self-built compensation mechanism is required...
RabbitMQ: low latency, but limited cluster scalability, with peak throughput of tens of thousands of TPS...
====================Round 1 Response====================
Considering the core requirements of e-commerce scenarios (transactional messages, delayed messages, ordering, and peak handling), Apache RocketMQ is recommended. If the team already has a Kafka ecosystem or needs strong real-time analytics, Kafka is also a viable option.
====================Round 2 Thinking Process====================
The user is asking why Kafka was excluded. Looking back at my previous thinking, I did not exclude Kafka — I gave it a 4-star rating. Let me refer to the earlier detailed comparison to explain...
In the previous round of thinking, I compared RocketMQ and Kafka in terms of transactional messages, delayed messages, and ordering. Kafka's main weakness is that additional architectural design is needed to make up for e-commerce-specific semantics...
====================Round 2 Response====================
I did not exclude Kafka. Kafka performs excellently in throughput and ecosystem. RocketMQ scored slightly higher because of how well its "out-of-the-box" capabilities match e-commerce core workflows: RocketMQ natively supports transactional and delayed messages, while Kafka requires implementing them yourself through architectural patterns such as the Outbox Pattern. If the team already has a Kafka ecosystem, Kafka is fully capable of handling tens of millions of messages per day.
Node.js
Sample Code
import OpenAI from "openai";
import process from 'process';
const openai = new OpenAI({
    apiKey: process.env.DASHSCOPE_API_KEY,
    // Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    baseURL: 'https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1'
});
async function main() {
    // First conversation turn
    let firstReasoning = '';
    let firstContent = '';
    let isAnswering = false;
    const stream1 = await openai.chat.completions.create({
        model: 'qwen3.7-plus',
        messages: [{ role: 'user', content: 'I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one.' }],
        stream: true,
        enable_thinking: true
    });
    console.log('='.repeat(20) + 'Round 1 Thinking Process' + '='.repeat(20));
    for await (const chunk of stream1) {
        if (!chunk.choices?.length) continue;
        const delta = chunk.choices[0].delta;
        if (delta.reasoning_content !== undefined && delta.reasoning_content !== null) {
            firstReasoning += delta.reasoning_content;
            if (!isAnswering) process.stdout.write(delta.reasoning_content);
        }
        if (delta.content !== undefined && delta.content) {
            if (!isAnswering) {
                console.log('\n' + '='.repeat(20) + 'Round 1 Response' + '='.repeat(20));
                isAnswering = true;
            }
            process.stdout.write(delta.content);
            firstContent += delta.content;
        }
    }
    // Second turn: pass the reasoning process
    let reasoningContent = '';
    let answerContent = '';
    isAnswering = false;
    const stream2 = await openai.chat.completions.create({
        model: 'qwen3.7-plus',
        messages: [
            { role: 'user', content: 'I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one.' },
            {
                role: 'assistant',
                content: firstContent,
                reasoning_content: firstReasoning
            },
            { role: 'user', content: 'Why did you exclude Kafka in your comparison?' }
        ],
        stream: true,
        enable_thinking: true,
        // Pass preserve_thinking as a top-level parameter
        preserve_thinking: true
    });
    console.log('\n' + '='.repeat(20) + 'Round 2 Thinking Process' + '='.repeat(20));
    for await (const chunk of stream2) {
        if (!chunk.choices?.length) continue;
        const delta = chunk.choices[0].delta;
        if (delta.reasoning_content !== undefined && delta.reasoning_content !== null) {
            if (!isAnswering) process.stdout.write(delta.reasoning_content);
            reasoningContent += delta.reasoning_content;
        }
        if (delta.content !== undefined && delta.content) {
            if (!isAnswering) {
                console.log('\n' + '='.repeat(20) + 'Round 2 Response' + '='.repeat(20));
                isAnswering = true;
            }
            process.stdout.write(delta.content);
            answerContent += delta.content;
        }
    }
}
main();
Response
====================Round 1 Thinking Process====================
The user needs to choose a message queue for an e-commerce system with 10 million messages per day. Let me compare mainstream solutions across dimensions such as throughput, reliability, delayed messages, and transaction support...
====================Round 1 Response====================
Considering the core requirements of e-commerce scenarios, Apache RocketMQ is recommended. If the team already has a Kafka ecosystem, Kafka is also a viable option.
====================Round 2 Thinking Process====================
The user is asking why Kafka was excluded. Referring to my previous thinking, I did not exclude Kafka...
====================Round 2 Response====================
I did not exclude Kafka. Kafka performs excellently in throughput and ecosystem. RocketMQ scored slightly higher because of how well its "out-of-the-box" capabilities match e-commerce core workflows.
HTTP
Sample Code
curl
# base_url differs by region. Set it for your region
curl -X POST https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1/chat/completions \
-H "Authorization: Bearer $DASHSCOPE_API_KEY" \
-H "Content-Type: application/json" \
-d '{
    "model": "qwen4-max",
    "messages": [
        {
            "role": "user",
            "content": "I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one."
        },
        {
            "role": "assistant",
            "content": "Considering the core requirements of e-commerce scenarios, Apache RocketMQ is recommended.",
            "reasoning_content": "The user needs to choose a message queue for an e-commerce system with 10 million messages per day. RocketMQ natively supports transactional and delayed messages, making it better suited to e-commerce scenarios. Kafka offers extremely high throughput but requires a self-built compensation mechanism."
        },
        {
            "role": "user",
            "content": "Why did you exclude Kafka in your comparison?"
        }
    ],
    "stream": true,
    "stream_options": {
        "include_usage": true
    },
    "enable_thinking": true,
    "preserve_thinking": true
}'
Response
The following response example uses qwen3.8-max to illustrate the response fields.
data: {"choices":[{"delta":{"content":null,"role":"assistant","reasoning_content":""},"index":0,"logprobs":null,"finish_reason":null}],"object":"chat.completion.chunk","usage":null,"created":1743523200,"system_fingerprint":null,"model":"qwen4-max","id":"chatcmpl-example-001"}
.....
data: {"choices":[{"finish_reason":"stop","delta":{"content":"","reasoning_content":null},"index":0,"logprobs":null}],"object":"chat.completion.chunk","usage":null,"created":1743523200,"system_fingerprint":null,"model":"qwen4-max","id":"chatcmpl-example-001"}
data: {"choices":[],"object":"chat.completion.chunk","usage":{"prompt_tokens":3463,"completion_tokens":2387,"total_tokens":5850},"created":1743523200,"system_fingerprint":null,"model":"qwen4-max","id":"chatcmpl-example-001"}
data: [DONE]
DashScope
NoteJava SDK does not currently support preserve_thinking parameter. When Calling via HTTP, please put preserve_thinkinginto parameters object.
Python
Sample Code
import os
import dashscope
# This configuration is for the Singapore region. Replace {WorkspaceId} with your actual workspace ID. The region value varies by region.
client = dashscope.Client(
    # If the environment variable is unset, replace the next line with your Model Studio API key: api_key="sk-xxx"
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    workspace="{WorkspaceId}",
    region="ap-southeast-1",
)
# First conversation turn
messages = [
    {"role": "user", "content": [{"text": "I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one."}]}
]
first_reasoning = ""
first_content = ""
is_answering = False
completion = client.multimodal.chat.create(
    model="qwen4-max",
    messages=messages,
    enable_thinking=True,
    stream=True,
    # Streaming is incremental by default: each chunk contains only newly generated content.
)
print("=" * 20 + "Round 1 Thinking Process" + "=" * 20)
for chunk in completion:
    # Get the current chunk content (incremental output by default)
    content_text = chunk.choices[0].delta.content or ""
    reasoning_text = chunk.choices[0].delta.reasoning_content or ""
    if content_text == "" and reasoning_text == "":
        pass
    else:
        if reasoning_text != "" and content_text == "":
            print(reasoning_text, end="", flush=True)
            first_reasoning += reasoning_text
        elif content_text != "":
            if not is_answering:
                print("\n" + "=" * 20 + "Round 1 Response" + "=" * 20)
                is_answering = True
            print(content_text, end="", flush=True)
            first_content += content_text
# Second turn: pass the reasoning process
messages = [
    {"role": "user", "content": [{"text": "I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one."}]},
    {
        "role": "assistant",
        "content": [{"text": first_content}],
        "reasoning_content": first_reasoning,
    },
    {"role": "user", "content": [{"text": "Why did you exclude Kafka in your comparison?"}]},
]
reasoning_content = ""
answer_content = ""
is_answering = False
completion = client.multimodal.chat.create(
    model="qwen4-max",
    messages=messages,
    enable_thinking=True,
    # Pass the reasoning process through parameters (preserve_thinking is outside the SDK method signature)
    parameters={"preserve_thinking": True},
    stream=True,
    # Streaming is incremental by default: each chunk contains only newly generated content.
)
print("\n" + "=" * 20 + "Round 2 Thinking Process" + "=" * 20)
for chunk in completion:
    # Get the current chunk content (incremental output by default)
    content_text = chunk.choices[0].delta.content or ""
    reasoning_text = chunk.choices[0].delta.reasoning_content or ""
    if content_text == "" and reasoning_text == "":
        pass
    else:
        if reasoning_text != "" and content_text == "":
            print(reasoning_text, end="", flush=True)
            reasoning_content += reasoning_text
        elif content_text != "":
            if not is_answering:
                print("\n" + "=" * 20 + "Round 2 Response" + "=" * 20)
                is_answering = True
            print(content_text, end="", flush=True)
            answer_content += content_text
Response
====================Round 1 Thinking Process====================
The user needs to choose a message queue for an e-commerce system with 10 million messages per day. Let me compare mainstream solutions across dimensions such as throughput, reliability, delayed messages, and transaction support...
====================Round 1 Response====================
Considering the core requirements of e-commerce scenarios, Apache RocketMQ is recommended. If the team already has a Kafka ecosystem, Kafka is also a viable option.
====================Round 2 Thinking Process====================
The user is asking why Kafka was excluded. Referring to my previous thinking, I did not exclude Kafka...
====================Round 2 Response====================
I did not exclude Kafka. Kafka performs excellently in throughput and ecosystem. RocketMQ scored slightly higher because of how well its "out-of-the-box" capabilities match e-commerce core workflows.
HTTP
Sample Code
curl
# base_url differs by region. Set it for your region
curl -X POST "https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation" \
-H "Authorization: Bearer $DASHSCOPE_API_KEY" \
-H "Content-Type: application/json" \
-H "X-DashScope-SSE: enable" \
-d '{
    "model": "qwen4-max",
    "input":{
        "messages":[
            {
                "role": "user",
                "content": [{"text": "I need to choose a message queue for an e-commerce system with 10 million messages per day. Please recommend one."}]
            },
            {
                "role": "assistant",
                "content": [{"text": "Considering the core requirements of e-commerce scenarios, Apache RocketMQ is recommended."}],
                "reasoning_content": "The user needs to choose a message queue for an e-commerce system with 10 million messages per day. RocketMQ natively supports transactional and delayed messages, making it better suited to e-commerce scenarios. Kafka offers extremely high throughput but requires a self-built compensation mechanism."
            },
            {
                "role": "user",
                "content": [{"text": "Why did you exclude Kafka in your comparison?"}]
            }
        ]
    },
    "parameters":{
        "enable_thinking": true,
        "preserve_thinking": true,
        "incremental_output": true,
        "result_format": "message"
    }
}'
Response
id:1
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"The user","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":3466,"output_tokens":3,"input_tokens":3463,"output_tokens_details":{"reasoning_tokens":1}},"request_id":"example-request-001"}
id:2
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":" is asking a follow-up","role":"assistant"},"finish_reason":"null"}]},"usage":{"total_tokens":3467,"output_tokens":4,"input_tokens":3463,"output_tokens_details":{"reasoning_tokens":2}},"request_id":"example-request-001"}
......
id:200
event:result
:HTTP_STATUS/200
data:{"output":{"choices":[{"message":{"content":"","reasoning_content":"","role":"assistant"},"finish_reason":"stop"}]},"usage":{"total_tokens":5850,"output_tokens":2387,"input_tokens":3463,"output_tokens_details":{"reasoning_tokens":1347}},"request_id":"example-request-001"}
Other Features
Billing Details
- 
Thinking content is billed by Output Token. 
- 
Some hybrid thinking models have different prices in thinking and non-thinking modes. If the model does not Output Thinking Process in thinking mode, it is billed at the non-thinking mode price. 
FAQ
Q: What happens if I pass reasoning_effort="none" and enable_thinking=False together in Chat Completions?
If the model supports turning off thinking with reasoning_effort="none", passing it together with extra_body={"chat_template_kwargs": {"enable_thinking": False}} returns HTTP 200 and the final answer without reasoning content.
Q: How to disable thinking mode?
Whether the thinking mode can be disabled depends on the model used:
- Hybrid thinking mode models (such as qwen3.6-plus, deepseek-v4-pro): enable_thinkingset tofalseto disable;
- Thinking-only mode models (such as glm-5.3, kimi-k2.7-code): cannot be disabled.
- kimi-k3.1-pro and kimi-k3 enable thinking by default. Set enable_thinking=falseto disable it, but keeping it enabled is recommended. For kimi-k3.1-pro, disabling thinking significantly degrades output quality, so keeping it enabled is strongly recommended.
Q: How to troubleshoot slow qwen3.7-plus responses?
qwen3.7-plus is a hybrid thinking mode model and enables thinking mode by default. The Thinking Process generates a large number of reasoning Tokens (measured to account for over 60% of the total Output Tokens), so the total time of a single Calling is significantly longer than that of the non-thinking mode. The Token generation speed itself is not abnormal (measured at approximately 52-54 Tokens/s), and the difference in total time mainly comes from the number of Tokens generated by the Thinking Process, rather than the Model or network slowing down.
Troubleshooting steps:
- Confirm whether thinking mode is Enable. qwen3.7-plus is Enable by default, which can be determined by whether the reasoning_contentField is returned in the response.
- Check the completion_tokensandreasoning_tokensin the response usage. Ifreasoning_tokensis relatively high, the total time consumption is an expected behavior of the Thinking mode.
- If no Thinking Process is needed, set enable_thinkingtofalseto disable the Thinking mode. Once disabled, the Output Token is significantly reduced, and the actual total time can be reduced by 60%-75%.
- If you need to retain the Thinking capability, you can switch toStream to obtain the first Token more quickly and view the Thinking Process in real time, avoiding long waits for the complete response.
The usage statistics display the overall time consumption of a single Calling (including the generation time of the Thinking Token), rather than the generation latency of a single Token.
Q: How to call deep thinking models in non-streaming (synchronous) mode?
The examples in this article use Stream by default (Recommend, you can view the Thinking Process in real time and avoid long waits). The commercial version Deep Think Model (such as qwen-plus, qwen-flash, etc.) also supports non-stream (synchronous) Output, returning the complete Thinking Process and response at once.
When changing the streaming example to non-streaming, please modifyResult parsing code: non-streaming Calling returns a complete Response object (
completion), cannot iterate throughfor chunk in completionas in the streaming Sample Code (otherwise an error'tuple' object has no attribute 'choices'will be raised), and should directly readcompletion.choices[0].message.reasoning_content(Thinking Process) andcompletion.choices[0].message.content(reply content). In addition,stream=Falsecannot set thestream_optionsParameter.
The following uses the OpenAI-compatible interface with non-streaming Calling of qwen4-max with thinking mode enabled as an example:
from openai import OpenAI
import os
client = OpenAI(
    # API keys differ by region. Get an API key: https://www.alibabacloud.com/help/model-studio/get-api-key
    # If the environment variable is unset, insert your Model Studio API key: api_key="sk-xxx"
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    # Singapore configuration. Replace {WorkspaceId} with your actual workspace ID. Configurations differ by region.
    base_url="https://{WorkspaceId}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
)
completion = client.chat.completions.create(
    model="qwen4-max",  # Replace with a deep thinking model that supports non-streaming output
    messages=[{"role": "user", "content": "Who are you"}],
    extra_body={"enable_thinking": True},
    stream=False,  # Non-streaming (synchronous) output; stream_options cannot be set when stream=False
)
# Non-streaming returns a complete response object; read message directly without iterating
message = completion.choices[0].message
print("=" * 20 + "Thinking Process" + "=" * 20 + "\n")
print(getattr(message, "reasoning_content", "") or "")
print("\n" + "=" * 20 + "Complete Response" + "=" * 20 + "\n")
print(message.content)
Some models (such as qwen3.5-122b-a10b, qwen3.5-27b and other open-source versions) only support Stream output, and non-streaming Calling will result in an error
parameter.enable_thinking only support stream call. For such models, please Use streaming Calling.
Q: How to purchase Tokens after the free quota is exhausted?
Go to [Fees and Costs](https://usercenter2-intl.console.alibabacloud.com/billing/#/account/overview)center to top up, keeping your account balance sufficient to call models normally.
After exceeding the Free Quota, billing is automatic at minute-level intervals. For consumption details, please go to ;
[Bill Details](https://usercenter2-intl.console.alibabacloud.com/finance/expense-report/expense-detail)to view.
Q: Can I upload images or documents for questioning?
Qwen4-35B-A3B accepts text, images, and video. Qwen3-VL supports deep thinking with image inputs.
Q: How to view Token consumption and call count?
After Model Calling occursminute-levelcan be viewed in the monitoring chart. Log in to the Monitoring page ([Singapore](https://modelstudio.console.alibabacloud.com/model/telemetry) or [Beijing](https://modelstudio.console.alibabacloud.com/model/telemetry)), select from the left navigation barOperations Management > Monitoringto enter the monitoring overview page, set query conditions (for example, select time range, workspace, etc.), then in theModelsarea, find the target model and clickView Detailsto view the call statistics of the model. For more information, see [Monitoring](/help/en/model-studio/model-telemetry) docs.
Monitoring data is updated at minute level and is for reference only; it is not used as a billing basis.
Q: What to do if a long prompt fails to generate or times out?
When Calling the model with long prompts, generation failure or response timeout usually occurs because the thinking mode is enabled (enable_thinking is true). The thinking mode will increase processing time, and in long prompt scenarios may cause response truncation or request timeout.
Solution:
- Disable thinking mode: Set enable_thinkingtofalse, reducing processing time from about 50 s to about 30 s.
- Enable Stream: Set streamset totrueto avoid the timeout limit of non-streaming calls.
- Increase the timeout: If you need to keep thinking mode, set the client timeout to 180 seconds or above.
Q: What to do if a third-party client disconnects after outputting a thinking tag when calling a deep thinking model?
This is a client-side issue, not the model limiting the Thinking Process output. The Bailian platform uses enable_thinking parameter to control the thinking mode toggle, and the model returns reasoning_content Field contains the complete Thinking Process content, and the model will normally return the thinking content. Disconnections are usually caused by client network fluctuations or client version compatibility issues.
Troubleshooting steps:
- Check the stability of the client network connection.
- Upgrade the client to the latest version.
- View the client logs to confirm the association between the disconnection time point and the thinking tag Output.
You can also Calling the model directly via the DashScope API to verify whether the thinking function is working properly.
API Reference
For the input and Output parameters of the Deep Think model, please see[Text Generation](/help/en/model-studio/qwen-api-reference).
Error Code
If an execution error occurs, see [Error Code](/help/en/model-studio/error-code) to troubleshoot and resolve.