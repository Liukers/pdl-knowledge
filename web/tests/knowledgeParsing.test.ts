import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PdlDocumentParsing from "../src/components/PdlDocumentParsing/index.vue";

const api = vi.hoisted(() => ({ getDocumentParsing: vi.fn() }));
vi.mock("@/api/knowledge", () => api);

const versions = [
  { version: 2, status: "failed", filename: "扫描件.pdf" },
  { version: 1, status: "ready", filename: "员工手册.md" }
];
const ready = {
  document_id: "document-id",
  version: 1,
  current_version: 1,
  filename: "员工手册.md",
  status: "ready",
  parser: "markdown",
  chunker_version: "v1",
  failure_reason: null,
  parsed_text: "# 休假\n<script>alert('xss')</script>",
  versions,
  chunks: [
    {
      chunk_index: 0,
      heading_path: ["员工手册", "休假"],
      token_count: 8,
      character_count: 9,
      content: "年假十五天"
    }
  ]
};
const failed = {
  ...ready,
  version: 2,
  filename: "扫描件.pdf",
  status: "failed",
  parser: "pdf",
  failure_reason: "扫描件或无文本 PDF 不支持",
  parsed_text: null,
  chunks: []
};

const stubs = {
  "el-dialog": { template: "<div><slot /><slot name='footer' /></div>" },
  "el-select": {
    name: "ElSelect",
    template: "<select><slot /></select>"
  },
  "el-option": {
    props: ["label", "value"],
    template: "<option :value='value'>{{ label }}</option>"
  },
  "el-skeleton": true,
  "el-alert": {
    props: ["title"],
    template: "<div role='alert'>{{ title }}</div>"
  },
  "el-button": { template: "<button><slot /></button>" },
  "el-tabs": { template: "<div><slot /></div>" },
  "el-tab-pane": { template: "<section><slot /></section>" },
  "el-empty": { props: ["description"], template: "<p>{{ description }}</p>" }
};

describe("document parsing preview", () => {
  beforeEach(() => {
    api.getDocumentParsing.mockReset();
    api.getDocumentParsing.mockImplementation((_id: string, version?: number) =>
      Promise.resolve(version === 2 ? failed : ready)
    );
  });

  it("keeps the ready version usable and shows a selected failure honestly", async () => {
    const wrapper = mount(PdlDocumentParsing, {
      props: { modelValue: true, documentId: "document-id" },
      global: { stubs }
    });
    await flushPromises();
    expect(wrapper.text()).toContain("年假十五天");
    expect(wrapper.text()).toContain("8 Tokens · 9 字符");
    expect(wrapper.find("script").exists()).toBe(false);

    await wrapper
      .findComponent({ name: "ElSelect" })
      .vm.$emit("update:modelValue", 2);
    await wrapper.findComponent({ name: "ElSelect" }).vm.$emit("change", 2);
    await flushPromises();
    expect(api.getDocumentParsing).toHaveBeenLastCalledWith("document-id", 2);
    expect(wrapper.text()).toContain("扫描件或无文本 PDF 不支持");
    expect(wrapper.text()).toContain("此版本没有可预览的解析文本");
    expect(wrapper.text()).not.toContain("年假十五天");
  });
});
